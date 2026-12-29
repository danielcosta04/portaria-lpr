import json, math, os, re, sqlite3, urllib.request
from datetime import datetime
import cv2
import numpy as np
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

MODO = os.getenv("MODO", "condominio")          # condominio | estacionamento
VALOR_HORA = float(os.getenv("VALOR_HORA", "10"))
TOLERANCIA_MIN = int(os.getenv("TOLERANCIA_MIN", "15"))
API_URL = os.getenv("CONSULTA_API_URL", "")     # ex.: https://fornecedor/consulta/{placa}
API_TOKEN = os.getenv("CONSULTA_API_TOKEN", "")
BANCO = os.getenv("BANCO", "garagem.db")
app = FastAPI(title="Portaria LPR")
_alpr = None

def db():
    c = sqlite3.connect(BANCO, timeout=10)
    c.row_factory = sqlite3.Row
    return c

with db() as c:
    c.executescript("""
    CREATE TABLE IF NOT EXISTS veiculos(placa TEXT PRIMARY KEY, nome TEXT DEFAULT '',
      unidade TEXT DEFAULT '', autorizado INTEGER DEFAULT 0, info TEXT DEFAULT '', criado TEXT);
    CREATE TABLE IF NOT EXISTS movimentos(id INTEGER PRIMARY KEY, placa TEXT, entrada TEXT,
      saida TEXT, valor REAL);
    """)

def agora():
    return datetime.now().isoformat(timespec="seconds")

def normalizar(placa):
    p = re.sub(r"[^A-Z0-9]", "", placa.upper())
    # padrão antigo (ABC1234) e Mercosul (ABC1D23)
    if not re.fullmatch(r"[A-Z]{3}\d[A-Z0-9]\d{2}", p):
        raise HTTPException(422, f"Placa inválida: {p or '(vazia)'}")
    return p

def consultar_api(placa):
    """Consulta opcional a um serviço externo de dados do veículo."""
    if not API_URL:
        return ""
    req = urllib.request.Request(API_URL.format(placa=placa),
                                 headers={"Authorization": f"Bearer {API_TOKEN}"})
    try:
        with urllib.request.urlopen(req, timeout=4) as r:
            return json.dumps(json.load(r), ensure_ascii=False)
    except Exception:
        return ""   # a portaria não pode parar se o serviço cair

def registrar(placa, sentido):
    placa, hora = normalizar(placa), agora()
    with db() as c:
        novo = c.execute("SELECT 1 FROM veiculos WHERE placa=?", (placa,)).fetchone() is None
    info = consultar_api(placa) if novo and sentido == "entrada" else ""
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        if sentido == "entrada":   # cadastro automático na entrada
            c.execute("INSERT OR IGNORE INTO veiculos(placa,info,criado) VALUES(?,?,?)", (placa, info, hora))
        v = c.execute("SELECT * FROM veiculos WHERE placa=?", (placa,)).fetchone()
        aberto = c.execute("SELECT * FROM movimentos WHERE placa=? AND saida IS NULL", (placa,)).fetchone()
        liberado = bool(v and v["autorizado"])
        valor = None
        if sentido == "entrada":
            if MODO == "condominio" and not liberado:
                msg = "Não autorizado: chamar a portaria"
            elif aberto:
                msg = "Veículo já está dentro"
            else:
                c.execute("INSERT INTO movimentos(placa,entrada) VALUES(?,?)", (placa, hora))
                msg = "Entrada liberada"
        elif not aberto:
            msg = "Sem entrada registrada: conferir"
        else:
            if MODO == "estacionamento":
                minutos = (datetime.fromisoformat(hora) - datetime.fromisoformat(aberto["entrada"])).total_seconds() / 60
                valor = 0.0 if liberado or minutos <= TOLERANCIA_MIN else math.ceil(minutos / 60) * VALOR_HORA
            c.execute("UPDATE movimentos SET saida=?, valor=? WHERE id=?", (hora, valor, aberto["id"]))
            msg = "Saída registrada" if not valor else f"Cobrar R$ {valor:.2f}"
    return {"placa": placa, "mensagem": msg, "valor": valor,
            "nome": v["nome"] if v else "", "unidade": v["unidade"] if v else ""}

def ler_placas(img):
    global _alpr
    if _alpr is None:
        from fast_alpr import ALPR
        _alpr = ALPR(detector_model="yolo-v9-t-384-license-plate-end2end",
                     ocr_model="cct-xs-v2-global-model")
    achadas = []
    for r in _alpr.predict(img):
        if r.ocr and r.ocr.text.strip("_"):
            conf = float(np.mean(r.ocr.confidence))
            achadas.append({"placa": r.ocr.text.replace("_", ""), "confianca": round(conf, 3)})
    return achadas

class Leitura(BaseModel):
    placa: str
    sentido: str = "entrada"

class Veiculo(BaseModel):
    placa: str
    nome: str = ""
    unidade: str = ""
    autorizado: bool = True

def validar_sentido(s):
    if s not in ("entrada", "saida"):
        raise HTTPException(422, "sentido deve ser entrada ou saida")

@app.get("/")
def pagina():
    return FileResponse(os.path.join(os.path.dirname(__file__), "static", "index.html"))

@app.post("/api/leitura")
def leitura(d: Leitura):
    validar_sentido(d.sentido)
    return registrar(d.placa, d.sentido)

@app.post("/api/foto")
def foto(sentido: str = "entrada", arquivo: UploadFile = File(...)):
    validar_sentido(sentido)
    img = cv2.imdecode(np.frombuffer(arquivo.file.read(), np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise HTTPException(422, "Imagem inválida")
    saida = []
    for a in ler_placas(img):
        try:
            if a["confianca"] < 0.8:
                saida.append({**a, "mensagem": "Leitura duvidosa: digitar a placa"})
            else:
                saida.append({**a, **registrar(a["placa"], sentido)})
        except HTTPException as e:
            saida.append({**a, "mensagem": e.detail})
    return saida

@app.post("/api/veiculos")
def salvar(v: Veiculo):
    p = normalizar(v.placa)
    with db() as c:
        c.execute("""INSERT INTO veiculos(placa,nome,unidade,autorizado,criado) VALUES(?,?,?,?,?)
          ON CONFLICT(placa) DO UPDATE SET nome=excluded.nome, unidade=excluded.unidade,
          autorizado=excluded.autorizado""", (p, v.nome, v.unidade, v.autorizado, agora()))
    return {"placa": p}

@app.get("/api/painel")
def painel():
    with db() as c:
        return {"modo": MODO,
          "veiculos": [dict(r) for r in c.execute("SELECT * FROM veiculos ORDER BY placa")],
          "movimentos": [dict(r) for r in c.execute("SELECT * FROM movimentos ORDER BY id DESC LIMIT 50")]}
