import json
import os
import shutil
import uuid
from pathlib import Path
from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func
from sqlalchemy.orm import Session

from .core.auth import create_token, get_current_user, hash_password, verify_password
from .core.config import settings
from .database import Base, engine, get_db, SessionLocal
from .models import AIConfig, ChatHistory, Document, Semester, Subject, User
from .schemas import (
    AIConfigUpdate, ChatRequest, LoginRequest, RegisterRequest,
    SemesterCreate, SubjectCreate, TokenResponse,
)
from .ai.document_loader import extract_text
from .ai.text_splitter import split_text
from .ai.vector_store import VectorStore
from .ai.llm_factory import LLMUnavailable, generate_answer

Base.metadata.create_all(bind=engine)
app = FastAPI(title="StudyPal API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
Path(settings.upload_dir).mkdir(parents=True, exist_ok=True)
vector_store = VectorStore(settings.chroma_dir)


def current_user(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> User:
    return get_current_user(authorization=authorization, db=db)


def require_admin(user: User = Depends(current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Administrator access required")
    return user


@app.on_event("startup")
def startup_seed():
    db = SessionLocal()
    try:
        if not db.query(User).filter(User.email == "admin@studypal.example.com").first():
            db.add(User(
                name="StudyPal Admin",
                email="admin@studypal.example.com",
                password_hash=hash_password(settings.admin_password),
                role="admin",
            ))
            db.commit()
        if not db.query(AIConfig).first():
            db.add(AIConfig(
                provider=settings.default_llm_provider,
                model_name=settings.default_llm_model,
                temperature=0.2,
                max_tokens=1024,
                is_active=True,
            ))
            db.commit()
    finally:
        db.close()


@app.get("/api/health")
def health():
    return {"status": "healthy", "database": "connected", "vector_store": "ready"}


@app.post("/api/auth/register")
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    if db.query(User).filter(User.email == payload.email.lower()).first():
        raise HTTPException(status_code=409, detail="An account with this email already exists")
    user = User(
        name=payload.name,
        email=payload.email.lower(),
        password_hash=hash_password(payload.password),
        role="student",
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return TokenResponse(access_token=create_token(user), name=user.name, role=user.role, user_id=user.id)


@app.post("/api/auth/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.lower()).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    return TokenResponse(access_token=create_token(user), name=user.name, role=user.role, user_id=user.id)


@app.get("/api/profile")
def profile(user: User = Depends(current_user)):
    return {"id": user.id, "name": user.name, "email": user.email, "role": user.role}


@app.get("/api/dashboard")
def dashboard(user: User = Depends(current_user), db: Session = Depends(get_db)):
    doc_count = db.query(func.count(Document.id)).filter(Document.user_id == user.id).scalar()
    semester_count = db.query(func.count(Semester.id)).filter(Semester.user_id == user.id).scalar()
    subject_count = db.query(func.count(Subject.id)).join(Semester).filter(Semester.user_id == user.id).scalar()
    recent = db.query(Document).filter(Document.user_id == user.id).order_by(Document.uploaded_at.desc()).limit(5).all()
    return {
        "document_count": doc_count,
        "semester_count": semester_count,
        "subject_count": subject_count,
        "recent_documents": [{
            "id": d.id, "filename": d.filename, "status": d.processing_status,
            "size": d.file_size, "uploaded_at": d.uploaded_at.isoformat(),
        } for d in recent],
    }


@app.get("/api/semesters")
def list_semesters(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.query(Semester).filter(Semester.user_id == user.id).order_by(Semester.created_at.desc()).all()
    return [{"id": row.id, "semester_name": row.semester_name} for row in rows]


@app.post("/api/semesters")
def create_semester(payload: SemesterCreate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    row = Semester(user_id=user.id, semester_name=payload.semester_name)
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "semester_name": row.semester_name}


@app.delete("/api/semesters/{semester_id}")
def delete_semester(semester_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    row = db.query(Semester).filter(Semester.id == semester_id, Semester.user_id == user.id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Semester not found")
    db.query(Subject).filter(Subject.semester_id == semester_id).delete(synchronize_session=False)
    db.delete(row)
    db.commit()
    return {"status": "deleted"}


@app.get("/api/subjects")
def list_subjects(semester_id: int | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    query = db.query(Subject).join(Semester).filter(Semester.user_id == user.id)
    if semester_id:
        query = query.filter(Subject.semester_id == semester_id)
    rows = query.order_by(Subject.created_at.desc()).all()
    return [{"id": row.id, "semester_id": row.semester_id, "subject_name": row.subject_name} for row in rows]


@app.post("/api/subjects")
def create_subject(payload: SubjectCreate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    semester = db.query(Semester).filter(Semester.id == payload.semester_id, Semester.user_id == user.id).first()
    if not semester:
        raise HTTPException(status_code=404, detail="Semester not found")
    row = Subject(semester_id=payload.semester_id, subject_name=payload.subject_name)
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "semester_id": row.semester_id, "subject_name": row.subject_name}


@app.get("/api/documents")
def list_documents(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.query(Document).filter(Document.user_id == user.id).order_by(Document.uploaded_at.desc()).all()
    return [{"id": d.id, "filename": d.filename, "file_type": d.file_type,
             "file_size": d.file_size, "status": d.processing_status,
             "uploaded_at": d.uploaded_at.isoformat(), "semester_id": d.semester_id,
             "subject_id": d.subject_id} for d in rows]


@app.post("/api/documents/upload")
async def upload_document(
    semester_id: int = Form(...),
    subject_id: int = Form(...),
    files: list[UploadFile] = File(...),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    semester = db.query(Semester).filter(Semester.id == semester_id, Semester.user_id == user.id).first()
    subject = db.query(Subject).filter(Subject.id == subject_id, Subject.semester_id == semester_id).first()
    if not semester or not subject:
        raise HTTPException(status_code=404, detail="Semester or subject not found")
    uploaded = []
    for file in files:
        suffix = Path(file.filename or "").suffix.lower()
        if suffix not in {".pdf", ".docx", ".txt"}:
            raise HTTPException(status_code=400, detail=f"Unsupported file type: {file.filename}")
        contents = await file.read()
        if len(contents) > 20 * 1024 * 1024:
            raise HTTPException(status_code=400, detail=f"File exceeds 20 MB: {file.filename}")
        safe_name = f"{uuid.uuid4().hex}{suffix}"
        user_dir = Path(settings.upload_dir) / str(user.id)
        user_dir.mkdir(parents=True, exist_ok=True)
        file_path = user_dir / safe_name
        file_path.write_bytes(contents)
        document = Document(
            user_id=user.id, semester_id=semester_id, subject_id=subject_id,
            filename=file.filename or safe_name, file_path=str(file_path),
            file_type=suffix, file_size=len(contents), processing_status="processing",
        )
        db.add(document)
        db.commit()
        db.refresh(document)
        try:
            pages = extract_text(str(file_path))
            chunks = split_text(pages)
            if not chunks:
                raise ValueError("No readable text could be extracted")
            vector_store.add_document_chunks(
                document.id, user.id, semester_id, subject_id, document.filename, chunks
            )
            document.processing_status = "completed"
        except Exception as exc:
            document.processing_status = "failed"
            document.processing_error = str(exc)
        db.commit()
        uploaded.append({"id": document.id, "filename": document.filename, "status": document.processing_status})
    return {"uploaded": uploaded}


@app.delete("/api/documents/{document_id}")
def delete_document(document_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    document = db.query(Document).filter(Document.id == document_id, Document.user_id == user.id).first()
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    vector_store.delete_document(document_id)
    path = Path(document.file_path)
    if path.exists():
        path.unlink()
    db.delete(document)
    db.commit()
    return {"status": "deleted"}


@app.post("/api/chat")
def chat(payload: ChatRequest, user: User = Depends(current_user), db: Session = Depends(get_db)):
    results = vector_store.search(
        payload.question,
        user.id,
        n_results=6,
        document_ids=payload.document_ids,
        semester_id=payload.semester_id,
        subject_id=payload.subject_id,
    )
    if not results:
        answer = "I could not find relevant information in your uploaded documents."
        sources = []
    else:
        context_parts = []
        sources = []
        for result in results:
            metadata = result["metadata"]
            page = metadata.get("page")
            filename = metadata.get("filename", "Unknown document")
            page_text = f", page {page}" if page is not None and int(page) >= 0 else ""
            context_parts.append(f"[Source: {filename}{page_text}]\n{result['text']}")
            source = {
                "document_id": metadata["document_id"],
                "filename": filename,
                "page": page if page is not None and int(page) >= 0 else None,
            }
            if source not in sources:
                sources.append(source)
        history = db.query(ChatHistory).filter(
            ChatHistory.user_id == user.id,
            ChatHistory.session_id == payload.session_id,
        ).order_by(ChatHistory.created_at.desc()).limit(6).all()
        history = [{"question": h.question, "answer": h.answer} for h in reversed(history)]
        config = db.query(AIConfig).filter(AIConfig.is_active == True).first()
        provider = config.provider if config else "ollama"
        model = config.model_name if config else settings.default_llm_model
        temperature = config.temperature if config else 0.2
        max_tokens = config.max_tokens if config else 1024
        try:
            answer = generate_answer(
                provider, model, temperature, max_tokens,
                payload.question, "\n\n".join(context_parts), history,
            )
        except LLMUnavailable as exc:
            answer = f"AI provider is unavailable: {exc}"
    row = ChatHistory(
        user_id=user.id, session_id=payload.session_id,
        question=payload.question, answer=answer, sources=json.dumps(sources),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "answer": answer, "sources": sources}


@app.get("/api/chat/history")
def chat_history(session_id: str = "default", user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.query(ChatHistory).filter(
        ChatHistory.user_id == user.id,
        ChatHistory.session_id == session_id,
    ).order_by(ChatHistory.created_at.asc()).all()
    return [{"id": r.id, "question": r.question, "answer": r.answer,
             "sources": json.loads(r.sources), "created_at": r.created_at.isoformat()} for r in rows]


@app.get("/api/admin/stats")
def admin_stats(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return {
        "users": db.query(func.count(User.id)).scalar(),
        "students": db.query(func.count(User.id)).filter(User.role == "student").scalar(),
        "documents": db.query(func.count(Document.id)).scalar(),
        "completed": db.query(func.count(Document.id)).filter(Document.processing_status == "completed").scalar(),
        "failed": db.query(func.count(Document.id)).filter(Document.processing_status == "failed").scalar(),
        "chat_messages": db.query(func.count(ChatHistory.id)).scalar(),
    }


@app.get("/api/admin/users")
def admin_users(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.query(User).order_by(User.created_at.desc()).all()
    return [{"id": u.id, "name": u.name, "email": u.email, "role": u.role,
             "created_at": u.created_at.isoformat()} for u in rows]


@app.patch("/api/admin/users/{user_id}/role")
def set_user_role(user_id: int, role: str, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    if role not in {"student", "admin"}:
        raise HTTPException(status_code=400, detail="Role must be student or admin")
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    user.role = role
    db.commit()
    return {"status": "updated"}


@app.get("/api/admin/config")
def get_ai_config(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    row = db.query(AIConfig).filter(AIConfig.is_active == True).first()
    if not row:
        return {"provider": "ollama", "model_name": settings.default_llm_model, "temperature": 0.2, "max_tokens": 1024}
    return {"provider": row.provider, "model_name": row.model_name,
            "temperature": row.temperature, "max_tokens": row.max_tokens}


@app.put("/api/admin/config")
def update_ai_config(payload: AIConfigUpdate, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    if payload.provider not in {"groq", "openai", "ollama"}:
        raise HTTPException(status_code=400, detail="Unsupported provider")
    db.query(AIConfig).update({"is_active": False})
    row = AIConfig(
        provider=payload.provider, model_name=payload.model_name,
        temperature=payload.temperature, max_tokens=payload.max_tokens, is_active=True,
    )
    db.add(row)
    db.commit()
    return {"status": "updated"}
