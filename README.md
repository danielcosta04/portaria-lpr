# Portaria LPR

Leitura de placas para garagem de condomínio ou estacionamento pago, com [FastALPR](https://ankandrew.github.io/fast-alpr/latest/), FastAPI e SQLite.

## Arquivos
| Arquivo | Função |
|---|---|
| `app.py` | Servidor, regras, banco de dados e API |
| `camera.py` | Lê a câmera e envia as placas ao servidor |
| `static/index.html` | Tela da portaria |
| `requirements.txt` | Dependências |

O banco `garagem.db` é criado sozinho na pasta de onde você roda o programa.

## Instalação
Precisa de Python 3.10 ou mais novo. Dentro da pasta do projeto:

Linux ou macOS:

    python3 -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt

Windows (PowerShell):

    py -m venv .venv
    .venv\Scripts\Activate.ps1
    pip install -r requirements.txt

Se o PowerShell bloquear a ativação, use o Prompt de Comando e rode `.venv\Scripts\activate.bat`.

## Como rodar
    uvicorn app:app

Abra http://127.0.0.1:8000. A primeira leitura baixa os modelos e precisa de internet.

### Câmera
Com o servidor ligado, abra outro terminal, ative o ambiente e rode:

    python camera.py 0 entrada
    python camera.py "rtsp://usuario:senha@IP:554/caminho" saida
    python camera.py video.mp4 entrada

`0` é a primeira webcam. O endereço RTSP varia conforme o fabricante da câmera. Use um terminal para cada câmera.

A placa só é enviada após 3 leituras em até 5 segundos, com confiança de 80% ou mais. A mesma placa não é reenviada por 60 segundos.

## Configuração
| Variável | Padrão | O que faz |
|---|---|---|
| `MODO` | `condominio` | `condominio` ou `estacionamento` |
| `VALOR_HORA` | `10` | Valor em reais por hora iniciada |
| `TOLERANCIA_MIN` | `15` | Minutos sem cobrança |
| `CONSULTA_API_URL` | vazio | Serviço externo, com `{placa}` no endereço |
| `CONSULTA_API_TOKEN` | vazio | Token enviado como `Bearer` |
| `BANCO` | `garagem.db` | Caminho do banco |

Defina antes de ligar o servidor. Linux ou macOS:

    MODO=estacionamento VALOR_HORA=12 uvicorn app:app

Windows (PowerShell):

    $env:MODO="estacionamento"; $env:VALOR_HORA="12"; uvicorn app:app

## Regras
- Toda placa nova é cadastrada na entrada, como não autorizada.
- **Condomínio:** só entra quem está autorizado.
- **Estacionamento:** todos entram. Autorizados (mensalistas) não pagam.
- Passada a tolerância, cobra cada hora iniciada desde a entrada.
- Para autorizar ou bloquear alguém, salve o cadastro da placa marcando ou desmarcando "Autorizado". Preencha também nome e unidade, pois o salvamento substitui os dois.
- São aceitas placas no padrão antigo (ABC1234) e Mercosul (ABC1D23).

## API
Com o servidor ligado, a documentação interativa fica em http://127.0.0.1:8000/docs.

| Rota | Uso |
|---|---|
| `POST /api/leitura` | `{"placa": "ABC1D23", "sentido": "entrada"}` |
| `POST /api/foto?sentido=entrada` | Envia uma imagem no campo `arquivo` |
| `POST /api/veiculos` | `{"placa": "ABC1D23", "nome": "Ana", "unidade": "101", "autorizado": true}` |
| `GET /api/painel` | Veículos e os últimos 50 movimentos |

A consulta externa só ocorre na primeira entrada de uma placa. A resposta (JSON) é guardada no campo `info`, visível em `/api/painel`, mas não na tela. Se o serviço falhar, a portaria continua funcionando.

## Acelerar a leitura (opcional)
Em `requirements.txt`, troque `fast-alpr[onnx]` por `fast-alpr[onnx-gpu]` (NVIDIA com CUDA), `fast-alpr[onnx-openvino]` (Intel) ou `fast-alpr[onnx-directml]` (Windows). Faça isso em um ambiente novo. Essas opções não foram testadas neste projeto.

## Problemas comuns
- **Placa não encontrada:** aproxime o zoom, melhore o ângulo e a iluminação.
- **"Leitura duvidosa":** digite a placa na tela.
- **"Falha ao enviar" na câmera:** confira se o servidor está ligado na porta 8000.
- **Câmera não abre:** teste o endereço RTSP no VLC.

## Segurança e limites
- Não há login. Não exponha o sistema na rede ou na internet sem autenticação e HTTPS.
- Placa e nome são dados pessoais (LGPD). Informe os usuários, restrinja o acesso e apague registros antigos. A tela não tem função de exclusão.
- Faça cópias de segurança do `garagem.db`.
- O sistema não abre cancela nem processa pagamentos.
- Testado com imagens de um vídeo e registros simulados. A tela no navegador e o `camera.py` com câmera real ainda precisam de teste.
