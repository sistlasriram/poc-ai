import os
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

os.environ["STUDYPAL_DATABASE_URL"] = f"sqlite:///{tempfile.gettempdir()}/studypal_test.db"
os.environ["STUDYPAL_UPLOAD_DIR"] = tempfile.gettempdir()
os.environ["STUDYPAL_CHROMA_DIR"] = str(Path(tempfile.gettempdir()) / "studypal_chroma_test")

from backend.main import app

client = TestClient(app)


def test_health():
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_register_login_and_profile():
    email = f"student-{os.urandom(4).hex()}@example.com"
    registration = client.post("/api/auth/register", json={
        "name": "Test Student", "email": email, "password": "StrongPass123",
    })
    assert registration.status_code == 200
    token = registration.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    profile = client.get("/api/profile", headers=headers)
    assert profile.status_code == 200
    assert profile.json()["email"] == email


def test_upload_and_process_txt_document():
    email = f"upload-{os.urandom(4).hex()}@example.com"
    registration = client.post("/api/auth/register", json={
        "name": "Upload Student", "email": email, "password": "StrongPass123",
    })
    token = registration.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    semester = client.post("/api/semesters", json={"semester_name": "Semester 1"}, headers=headers)
    assert semester.status_code == 200
    semester_id = semester.json()["id"]

    subject = client.post("/api/subjects", json={
        "semester_id": semester_id, "subject_name": "Database Systems",
    }, headers=headers)
    assert subject.status_code == 200
    subject_id = subject.json()["id"]

    response = client.post(
        "/api/documents/upload",
        data={"semester_id": str(semester_id), "subject_id": str(subject_id)},
        files={"files": ("database.txt", b"Normalization reduces data redundancy in databases.", "text/plain")},
        headers=headers,
    )
    assert response.status_code == 200
    uploaded = response.json()["uploaded"]
    assert uploaded[0]["status"] == "completed"

    chat_response = client.post(
        "/api/chat",
        json={
            "question": "What does normalization do?",
            "session_id": f"test-{os.urandom(4).hex()}",
            "semester_id": semester_id,
            "subject_id": subject_id,
        },
        headers=headers,
    )
    assert chat_response.status_code == 200
    assert chat_response.json()["sources"][0]["filename"] == "database.txt"
