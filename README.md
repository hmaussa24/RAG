RAG local para asistencia de programacion

Este proyecto implementa un backend Python para RAG enfocado en codigo:
- Ingesta de repos Git
- Chunking por unidad logica
- Embeddings locales
- Qdrant como vector DB
- Retrieval hibrido BM25 + vector
- Endpoint /ask para consultar con Claude Sonnet

Requisitos
- Python 3.10+
- Qdrant local (docker recomendado)

Instalacion
1) Crear entorno
   python -m venv .venv
   source .venv/bin/activate
2) Instalar deps
   pip install -r requirements.txt
3) Levantar Qdrant (Docker Compose)
   docker compose up -d

Script rapido (opcional)
./scripts/qdrant.sh up
./scripts/qdrant.sh down
./scripts/qdrant.sh restart
./scripts/qdrant.sh logs

Levantar todo
./scripts/start_all.sh

Detener todo
./scripts/stop_all.sh

Logs en tiempo real (backend)
./scripts/tail_backend.sh

Variables de entorno
Configura estas variables en tu shell (o en un archivo .env manual):
- QDRANT_URL
- QDRANT_COLLECTION
- DATA_DIR
- REPOS_DIR
- BM25_INDEX_PATH
- EMBEDDINGS_PROVIDER
- EMBEDDINGS_MODEL
- CLAUDE_MODEL
- ANTHROPIC_API_KEY
 
Carga automatica
El backend ahora lee un archivo .env si existe (usa python-dotenv).
Ejemplo base en config/env.example.

Uso basico
1) Ingestar un repo (script)
   python scripts/ingest.py --repo https://github.com/tu-org/tu-repo.git
2) Levantar API
   uvicorn app.main:app --reload --port 8000
3) Consultar
   POST http://localhost:8000/ask
   { "question": "Como funciona X?" }

Frontend React (UI)
1) Instalar deps
   cd frontend
   npm install
2) Iniciar UI
   VITE_API_BASE_URL=http://127.0.0.1:8000 npm run dev
3) Abrir
   http://localhost:5173

Nota: La UI puede usar proxy o VITE_API_BASE_URL.

Ingesta por API
POST http://localhost:8000/ingest
{ "repo": "https://github.com/tu-org/tu-repo.git" }

Ingesta de repo local (en tu computadora)
POST http://localhost:8000/ingest
{ "repo": "/Users/tu-usuario/proyectos/mi-repo" }
Nota: puedes usar cualquier ruta absoluta.

Ingesta de repo local por selector (UI)
Configura LOCAL_REPOS_ROOT y usa:
GET http://localhost:8000/local-repos
POST http://localhost:8000/ingest-local
{ "name": "mi-repo" }

Jobs
GET http://localhost:8000/jobs/{job_id}
GET http://localhost:8000/jobs?limit=50

Errores de jobs
GET http://localhost:8000/jobs/errors

Listar repos indexados
GET http://localhost:8000/repos

Reindexar BM25
POST http://localhost:8000/reindex

Healthcheck
GET http://localhost:8000/health

Stats del indice
GET http://localhost:8000/stats

Chunks (lista)
GET http://localhost:8000/chunks?repo=mi-repo&lang=python&path_prefix=/ruta

Chunk detalle
GET http://localhost:8000/chunks/{chunk_id}

Filtros en /ask
Se puede filtrar por repo, path_prefix y lang:
{
  "question": "Donde se valida el token?",
  "filters": { "repo": "mi-repo", "lang": "python", "path_prefix": "/path/al/repo/src" }
}

