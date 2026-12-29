"""Lê uma câmera (USB, RTSP ou arquivo de vídeo) e envia as placas ao servidor.
Uso: python camera.py 0 entrada
     python camera.py "rtsp://usuario:senha@IP:554/..." saida"""
import json, sys, time, urllib.request
import cv2
from app import ler_placas, normalizar

fonte = sys.argv[1] if len(sys.argv) > 1 else "0"
sentido = sys.argv[2] if len(sys.argv) > 2 else "entrada"
fonte = int(fonte) if fonte.isdigit() else fonte
cap = cv2.VideoCapture(fonte)
vistas, enviadas, n = {}, {}, 0

while True:
    ok, quadro = cap.read()
    if not ok:
        if isinstance(fonte, str) and fonte.startswith("rtsp"):
            time.sleep(3); cap = cv2.VideoCapture(fonte); continue
        break
    n += 1
    if n % 5:          # analisa 1 a cada 5 quadros
        continue
    t = time.time()
    for a in ler_placas(quadro):
        try:
            p = normalizar(a["placa"])
        except Exception:
            continue
        if a["confianca"] < 0.8 or t - enviadas.get(p, 0) < 60:
            continue
        # só aceita a placa lida 3 vezes em até 5 segundos
        vistas[p] = [x for x in vistas.get(p, []) if t - x < 5] + [t]
        if len(vistas[p]) >= 3:
            req = urllib.request.Request("http://127.0.0.1:8000/api/leitura",
                data=json.dumps({"placa": p, "sentido": sentido}).encode(),
                headers={"Content-Type": "application/json"})
            try:
                print(json.load(urllib.request.urlopen(req, timeout=10)))
                enviadas[p] = t
            except Exception as e:
                print("Falha ao enviar:", e)
