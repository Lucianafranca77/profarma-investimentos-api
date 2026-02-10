api.py
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pathlib import Path
from datetime import datetime
import urllib.parse
import os

==========================
CONFIGURAÇÕES (Render-ready)
==========================
Senha via variável de ambiente (Render -> Environment Variables)
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "Profarma@2026")

DATA_DIR permite persistência em disco no Render (ex.: /var/data com Disk montado)
BASE_DIR = Path(file).parent
DATA_DIR = Path(os.getenv("DATA_DIR", str(BASE_DIR)))

UPLOAD_ROOT = DATA_DIR / "uploads"
META_DIR = DATA_DIR / "meta"

UPLOAD_ROOT.mkdir(parents=True, exist_ok=True)
META_DIR.mkdir(parents=True, exist_ok=True)

CORS:
- Para “não travar” no começo, pode ficar ["*"].
- Depois, recomendo restringir para: ["https://portal-ressarcimento.tess.page"]
ALLOWED_ORIGINS = os.getenv("ALLOWED_ORIGINS", "")
if ALLOWED_ORIGINS.strip() == "":
ALLOWED_ORIGINS_LIST = ["*"]
else:
# Permite lista separada por vírgula: "https://a.com,https://b.com"
ALLOWED_ORIGINS_LIST = [x.strip() for x in ALLOWED_ORIGINS.split(",") if x.strip()]

app = FastAPI(
title="API Portal Investimentos",
description="Backend para upload e distribuição central de Excel por contexto (ex: investimentos).",
version="1.1.0"
)

app.add_middleware(
CORSMiddleware,
allow_origins=ALLOWED_ORIGINS_LIST,
allow_credentials=True,
allow_methods=[""],
allow_headers=[""],
)

Servir arquivos estáticos (os Excels) em /files
Ex: /files/investimentos/latest.xlsx
app.mount("/files", StaticFiles(directory=str(UPLOAD_ROOT)), name="files")

==========================
FUNÇÕES AUXILIARES
==========================
def safe_context_name(context: str) -> str:
if not context:
context = "default"
return "".join(c for c in context if c.isalnum() or c in ("-", "_")).lower()

def get_context_dir(context: str) -> Path:
"""
Retorna a pasta onde serão salvos os arquivos de um contexto (ex: 'investimentos').
"""
safe_context = safe_context_name(context)
ctx_dir = UPLOAD_ROOT / safe_context
ctx_dir.mkdir(parents=True, exist_ok=True)
return ctx_dir

def get_meta_file(context: str) -> Path:
"""
Arquivo de meta (último upload) para um contexto específico.
"""
safe_context = safe_context_name(context)
return META_DIR / f"{safe_context}_meta.txt"

def save_meta(context: str, filename: str):
meta_path = get_meta_file(context)
ts = datetime.utcnow().isoformat()
meta_path.write_text(f"{filename}|{ts}", encoding="utf-8")

def load_meta(context: str):
meta_path = get_meta_file(context)
if not meta_path.exists():
return None
try:
content = meta_path.read_text(encoding="utf-8")
filename, ts = content.split("|", 1)
return {"filename": filename, "updated_at": ts}
except Exception:
return None

def build_file_url(request: Request, context: str, filename: str) -> str:
"""
Monta a URL pública do arquivo, baseada na URL da requisição.
Ex: https://api.seudominio.com/files/investimentos/latest.xlsx
"""
safe_context = safe_context_name(context)

# Importante: no Render, use uvicorn com --proxy-headers
base_url = str(request.base_url).rstrip("/")
path = f"/files/{urllib.parse.quote(safe_context)}/{urllib.parse.quote(filename)}"
return base_url + path

==========================
ENDPOINTS
==========================
@app.get("/health")
def health():
return {"ok": True, "service": "profarma-investimentos-api"}

@app.post("/upload")
async def upload_excel(
request: Request,
file: UploadFile = File(...),
admin_password: str = Form(...),
context: str = Form("investimentos")
):
"""
Recebe upload de Excel de um ADMIN, validando senha.
Salva como uploads/{context}/latest.xlsx e atualiza meta.
"""
# 1) Valida senha
if admin_password != ADMIN_PASSWORD:
raise HTTPException(status_code=401, detail="Senha do admin inválida")

# 2) Valida extensão
filename = file.filename or ""
if not (filename.lower().endswith(".xlsx") or filename.lower().endswith(".xls")):
    raise HTTPException(status_code=400, detail="Envie um arquivo .xlsx ou .xls")

# 3) Pasta do contexto
ctx_dir = get_context_dir(context)
dest_name = "latest.xlsx"
dest_path = ctx_dir / dest_name

# 4) Salva arquivo em disco
content = await file.read()
if not content:
    raise HTTPException(status_code=400, detail="Arquivo vazio")

with dest_path.open("wb") as f:
    f.write(content)

# 5) Atualiza meta
save_meta(context, dest_name)

# 6) Monta URL pública
file_url = build_file_url(request, context, dest_name)

return {
    "ok": True,
    "context": context,
    "file_url": file_url,
    "filename": dest_name,
    "updated_at": datetime.utcnow().isoformat()
}

@app.get("/meta")
def get_meta(request: Request, context: str = "investimentos"):
"""
Retorna informações sobre o último arquivo de um contexto.
Usado pelo HTML na TESS para descobrir qual Excel carregar.
"""
meta = load_meta(context)
if not meta:
return {
"ok": False,
"context": context,
"file_url": None,
"filename": None,
"updated_at": None,
"message": "Nenhum arquivo encontrado para este contexto."
}

file_url = build_file_url(request, context, meta["filename"])
return {
    "ok": True,
    "context": context,
    "file_url": file_url,
    "filename": meta["filename"],
    "updated_at": meta["updated_at"]
}