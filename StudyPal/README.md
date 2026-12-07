# StudyPal

StudyPal is a full-stack, RAG-based student study assistant using FastAPI, Streamlit, SQLAlchemy, and ChromaDB.

## Features

- Secure student and administrator authentication
- Semester and subject management
- PDF, DOCX, and TXT upload with extraction and validation
- User-isolated ChromaDB retrieval
- Groq, OpenAI, and Ollama LLM adapters
- Contextual chat history and source citations
- Student dashboard and administrator configuration
- Docker Compose deployment with persistent volumes

## Quick start

```powershell
cd "D:\poc ai\StudyPal"
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env

# Terminal 1
python -m uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000

# Terminal 2
python -m streamlit run frontend/app.py --server.address=0.0.0.0 --server.port=8501
```

Open http://localhost:8501.

Default administrator:

- Email: `admin@studypal.example.com`
- Local password: `Admin@123` (change it for any shared deployment).
- Render generates `STUDYPAL_ADMIN_PASSWORD`; find it in the service's Environment settings.

## Provider configuration

Set environment variables in `.env` or in the Admin Configuration page.

Groq:

```text
GROQ_API_KEY=your-key
```

OpenAI:

```text
OPENAI_API_KEY=your-key
```

Ollama must be running locally, for example:

```powershell
ollama serve
ollama pull gemma2:2b
```

Set `STUDYPAL_OLLAMA_BASE_URL` to your Ollama server URL.

## Docker

```powershell
docker compose up --build
```

Open http://localhost:8501. Persistent SQLite, uploads, and ChromaDB data are stored in Docker volumes.

## Deploy to Render

The `StudyPal/render.yaml` Blueprint deploys the FastAPI backend and Streamlit frontend as one Render web service. It uses Groq for hosted AI; Ollama on your local computer is not reachable from Render.

1. Push this project folder to a GitHub repository.
2. In Render, choose **New → Blueprint**, connect the repository, and select its branch.
3. When prompted, provide `GROQ_API_KEY` as a secret in Render. Do not commit the key or paste it into source files.
4. Deploy the Blueprint and open the generated `.onrender.com` URL shown in Render.

This Blueprint uses Render's free instance for a preview. Free instances sleep when idle and have ephemeral storage: uploaded documents, chat history, SQLite data, and ChromaDB vectors can be lost when the service sleeps or redeploys. For persistent real-world use, upgrade the service and attach persistent storage before accepting student uploads.

## Tests

```powershell
pytest -q
```

## API

Interactive documentation is available at http://localhost:8000/docs.
