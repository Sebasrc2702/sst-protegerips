# sst-protegerips

Suite modular para el área de medicina laboral y SG-SST de PROTEGER IPS, con arquitectura desacoplada en **Next.js (`web/`)**, **FastAPI (`api/`)** y **PostgreSQL 16 (`db/`)**.

## Arquitectura y estructura
```text
sst-protegerips/
├── api/                        # Backend FastAPI (Python 3.12, psycopg, werkzeug, pydantic)
│   ├── app/
│   │   ├── main.py             # Endpoints /api/auth/*, /api/opciones, /api/empresas, /api/auditoria, /api/diagnosticos/*
│   │   ├── db.py               # Conexión PostgreSQL y registrar_auditoria
│   │   ├── schemas.py          # Modelos Pydantic
│   │   └── services/           # Lógica de negocio (auth, diagnósticos, profesiogramas)
│   ├── Dockerfile
│   ├── .dockerignore
│   └── requirements.txt
├── web/                        # Frontend Next.js (App Router) + TypeScript + Tailwind CSS
│   ├── src/
│   │   ├── app/                # Layout y shell principal
│   │   ├── components/         # Login, Sidebar, Diagnósticos, Profesiogramas, Empresas, Auditoría
│   │   └── lib/api.ts          # Cliente HTTP conectado a NEXT_PUBLIC_API_URL
│   ├── Dockerfile
│   └── .dockerignore
├── db/
│   ├── schema.sql              # Tablas: empresas, opciones, usuarios, auditoria
│   └── seed.sql                # Opciones iniciales del sistema
├── _legacy_streamlit/          # Respaldo de la interfaz anterior en Streamlit
├── docker-compose.yml          # Servicios: db (5433), api (8000), web (3000)
├── .env.example
└── .gitignore
```

## Ejecución con Docker Compose

1. Crea `.env` a partir de `.env.example` si aún no existe:
   ```bash
   cp .env.example .env
   ```

2. Construye y levanta `db`, `api` y `web` (conservando el volumen `pg_sst_data` en el puerto `5433`):
   ```bash
   docker compose up -d --build --remove-orphans
   ```

3. Verifica el estado y logs:
   ```bash
   docker compose ps
   docker compose logs -f api web
   ```

4. Accede a:
   - **Frontend (Next.js):** `http://localhost:3000`
   - **Backend (FastAPI):** `http://localhost:8000/api/health`

### Usuario inicial (si el volumen `pg_sst_data` es nuevo)
```bash
HASH=$(docker compose exec -T api python -c "from werkzeug.security import generate_password_hash; print(generate_password_hash('CAMBIAR_CLAVE'))")
docker compose exec -T db psql -U postgres -d sst_protegerips -c "INSERT INTO usuarios (nombre, password_hash, activo) VALUES ('admin', '$HASH', TRUE);"
```
