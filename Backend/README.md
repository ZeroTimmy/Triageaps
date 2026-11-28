# Backend: API de triage y turnos APS (Python + FastAPI + PostgreSQL)

## Requisitos
- Python 3.12 o superior (al instalarlo, marca "Add python.exe to PATH")
- PostgreSQL con la base `triage` creada (ejecuta antes `db/schema.sql`)

## Ejecutar en tu computador (en la terminal de VS Code, dentro de la carpeta backend)
```
python -m venv venv
venv\Scripts\activate.bat
pip install -r requirements.txt
copy .env.example .env
```
Edita `.env`: pon la clave real de `triage_app` en `DATABASE_URL` y genera el `JWT_SECRET` con
`python -c "import secrets; print(secrets.token_urlsafe(64))"`.

Crea los usuarios y arranca la API:
```
python create_users.py
uvicorn app.main:app --reload
```
Comprueba en el navegador: http://localhost:8000/api/salud y http://localhost:8000/docs

## Conectar el frontend
En la carpeta del frontend, edita `.env` con `VITE_USE_MOCK=false` y `VITE_API_URL=http://localhost:8000`,
y reinicia `npm run dev`.

## Pruebas (no necesitan base de datos)
```
pip install pytest
pytest -q
```

## Publicar en Render
- Root Directory: `backend`
- Build Command: `pip install -r requirements.txt`
- Start Command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- Variables de entorno (en el panel de Render): DATABASE_URL (la de Neon), JWT_SECRET, CORS_ORIGINS
  (la URL de Vercel), ENV=production, TRUST_PROXY=true
