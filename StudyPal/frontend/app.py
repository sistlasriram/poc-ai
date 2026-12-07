import os
import uuid
from datetime import datetime

import requests
import streamlit as st

API_URL = os.getenv("STUDYPAL_API_URL", "http://127.0.0.1:8000").rstrip("/")

st.set_page_config(page_title="StudyPal - AI Study Assistant", page_icon=":material/school:", layout="wide")

st.markdown("""
<style>
 :root { --primary:#818cf8; --ink:#e5e7eb; --muted:#9ca3af; --panel:#111827; }
.stApp { background:#0b1220; color:var(--ink); }
[data-testid="stSidebar"] { background:#111827; }
[data-testid="stSidebar"] * { color:#f8fafc; }
.block-container { padding-top:2rem; max-width:1250px; }
.brand { font-size:28px; font-weight:800; letter-spacing:-.5px; color:#fff; }
.brand-sub { color:#9ca3af; font-size:13px; margin-bottom:18px; }
.card { background:var(--panel); border:1px solid #273449; border-radius:16px; padding:20px;
        box-shadow:0 8px 24px rgba(0,0,0,.18); margin-bottom:16px; }
.metric { font-size:30px; font-weight:800; color:#818cf8; }
.metric-label { color:#9ca3af; font-size:13px; }
.source { background:#172554; border-left:3px solid #818cf8; color:#dbeafe; padding:10px 12px; border-radius:8px;
          font-size:13px; margin:6px 0; }
.chat-user { background:#4f46e5; color:#ffffff; border-radius:16px 16px 4px 16px; padding:12px 16px;
             margin:8px 0 8px 15%; }
.chat-ai { background:#111827; border:1px solid #273449; color:#e5e7eb; border-radius:16px 16px 16px 4px; padding:12px 16px;
           margin:8px 15% 8px 0; }
.status-completed { color:#16833b; font-weight:700; } .status-failed { color:#b42318; font-weight:700; }
</style>
""", unsafe_allow_html=True)

if "token" not in st.session_state:
    st.session_state.token = None
    st.session_state.user = None


def api(method, path, json=None, files=None, data=None):
    headers = {"Authorization": f"Bearer {st.session_state.token}"} if st.session_state.token else {}
    candidates = [API_URL]
    for fallback in ("http://127.0.0.1:8000", "http://localhost:8000"):
        if fallback not in candidates:
            candidates.append(fallback)

    last_error = None
    for base_url in candidates:
        try:
            response = requests.request(
                method,
                f"{base_url}{path}",
                json=json,
                files=files,
                data=data,
                headers=headers,
                timeout=120,
            )
            content_type = response.headers.get("content-type", "")
            if "application/json" not in content_type:
                preview = response.text.strip().replace("\n", " ")[:160]
                last_error = (
                    f"Backend returned non-JSON content (HTTP {response.status_code}) "
                    f"from {base_url}{path}: {preview or 'empty response'}"
                )
                continue
            payload = response.json()
            if response.status_code >= 400:
                st.error(payload.get("detail", f"Request failed (HTTP {response.status_code})"))
                return None
            st.session_state["api_url"] = base_url
            return payload
        except (requests.RequestException, ValueError) as exc:
            last_error = str(exc)
            continue

    st.error(
        f"Cannot connect to the StudyPal backend. "
        f"Checked {API_URL}, http://127.0.0.1:8000, and http://localhost:8000. "
        f"Last error: {last_error}"
    )
    return None


def auth_screen():
    left, center, right = st.columns([1, 1.15, 1])
    with center:
        st.markdown("<div style='text-align:center;margin-top:12vh'><h1>StudyPal</h1><p>AI-powered semester-wise study assistant</p></div>", unsafe_allow_html=True)
        tab_login, tab_register = st.tabs(["Sign in", "Create account"])
        with tab_login:
            email = st.text_input("Email", key="login_email")
            password = st.text_input("Password", type="password", key="login_password")
            if st.button("Sign in", use_container_width=True, type="primary"):
                result = api("POST", "/api/auth/login", json={"email": email, "password": password})
                if result:
                    st.session_state.token = result["access_token"]
                    st.session_state.user = result
                    st.rerun()
        with tab_register:
            name = st.text_input("Full name")
            reg_email = st.text_input("Email", key="reg_email")
            reg_password = st.text_input("Password", type="password", key="reg_password")
            if st.button("Create account", use_container_width=True):
                result = api("POST", "/api/auth/register",
                             json={"name": name, "email": reg_email, "password": reg_password})
                if result:
                    st.session_state.token = result["access_token"]
                    st.session_state.user = result
                    st.rerun()


if not st.session_state.token:
    auth_screen()
    st.stop()

with st.sidebar:
    st.markdown("<div class='brand'>StudyPal</div><div class='brand-sub'>Student learning workspace</div>", unsafe_allow_html=True)
    role = st.session_state.user["role"]
    if role == "admin":
        page = st.radio("Navigation", ["Admin Dashboard", "Users", "Documents", "AI Configuration", "Vector Settings", "System Health"], label_visibility="collapsed")
    else:
        page = st.radio("Navigation", ["Dashboard", "My Documents", "Upload Documents", "Semesters", "Subjects", "AI Study Assistant", "Chat History", "Profile"], label_visibility="collapsed")
    st.divider()
    st.caption(st.session_state.user["name"])
    if st.button("Logout", use_container_width=True):
        st.session_state.token = None
        st.session_state.user = None
        st.rerun()


def semester_subject_inputs():
    semesters = api("GET", "/api/semesters") or []
    subjects = api("GET", "/api/subjects") or []
    semester_map = {row["semester_name"]: row["id"] for row in semesters}
    semester_name = st.selectbox("Semester", list(semester_map) if semester_map else ["Create a semester first"])
    semester_id = semester_map.get(semester_name)
    subject_map = {row["subject_name"]: row["id"] for row in subjects if row["semester_id"] == semester_id}
    subject_name = st.selectbox("Subject", list(subject_map) if subject_map else ["Create a subject first"])
    subject_id = subject_map.get(subject_name)
    return semester_id, subject_id


if page == "Dashboard":
    st.title("Good " + ("morning" if datetime.now().hour < 12 else "afternoon") + ", " + st.session_state.user["name"].split()[0])
    data = api("GET", "/api/dashboard") or {}
    c1, c2, c3 = st.columns(3)
    for col, value, label in zip([c1, c2, c3],
                                 [data.get("document_count", 0), data.get("semester_count", 0), data.get("subject_count", 0)],
                                 ["Documents", "Semesters", "Subjects"]):
        with col:
            st.markdown(f"<div class='card'><div class='metric'>{value}</div><div class='metric-label'>{label}</div></div>", unsafe_allow_html=True)
    st.subheader("Recent uploads")
    recent = data.get("recent_documents", [])
    if recent:
        for doc in recent:
            st.markdown(f"<div class='card'><b>{doc['filename']}</b><br><span class='status-{doc['status']}'>{doc['status'].title()}</span></div>", unsafe_allow_html=True)
    else:
        st.info("No documents yet. Upload your first study material.")

elif page == "Upload Documents":
    st.title("Upload study materials")
    st.caption("PDF, DOCX, and TXT files up to 20 MB each")

    semesters = api("GET", "/api/semesters") or []
    subjects = api("GET", "/api/subjects") or []

    if not semesters:
        st.warning("Create a semester before uploading documents.")
        semester_name = st.text_input("New semester name", placeholder="Semester 1")
        if st.button("Create semester", type="primary"):
            if semester_name.strip():
                if api("POST", "/api/semesters", json={"semester_name": semester_name.strip()}):
                    st.success("Semester created")
                    st.rerun()
            else:
                st.error("Enter a semester name.")
        st.stop()

    semester_id = st.selectbox(
        "Semester",
        [row["id"] for row in semesters],
        format_func=lambda row_id: next(row["semester_name"] for row in semesters if row["id"] == row_id),
    )
    semester_subjects = [row for row in subjects if row["semester_id"] == semester_id]

    if not semester_subjects:
        st.warning("Create a subject for this semester before uploading documents.")
        subject_name = st.text_input("New subject name", placeholder="Database Systems")
        if st.button("Create subject", type="primary"):
            if subject_name.strip():
                if api("POST", "/api/subjects", json={
                    "semester_id": semester_id,
                    "subject_name": subject_name.strip(),
                }):
                    st.success("Subject created")
                    st.rerun()
            else:
                st.error("Enter a subject name.")
        st.stop()

    subject_id = st.selectbox(
        "Subject",
        [row["id"] for row in semester_subjects],
        format_func=lambda row_id: next(row["subject_name"] for row in semester_subjects if row["id"] == row_id),
    )
    uploads = st.file_uploader(
        "Choose documents",
        type=["pdf", "docx", "txt"],
        accept_multiple_files=True,
        help="You can select multiple PDF, DOCX, or TXT files. Maximum size per file: 20 MB.",
    )

    ready = bool(uploads) and bool(semester_id) and bool(subject_id)
    if st.button("Upload and process", type="primary", disabled=not ready):
        files = [
            ("files", (
                file.name,
                file.getvalue(),
                file.type or "application/octet-stream",
            ))
            for file in uploads
        ]
        with st.spinner("Uploading and processing documents..."):
            result = api(
                "POST",
                "/api/documents/upload",
                files=files,
                data={"semester_id": semester_id, "subject_id": subject_id},
            )
        if result:
            completed = sum(1 for item in result["uploaded"] if item["status"] == "completed")
            failed = len(result["uploaded"]) - completed
            if completed:
                st.success(f"Successfully processed {completed} document(s).")
            if failed:
                for item in result["uploaded"]:
                    if item["status"] == "failed":
                        st.error(f"{item['filename']} could not be processed.")
            st.rerun()

elif page == "My Documents":
    st.title("My Documents")
    search = st.text_input("Search documents")
    documents = api("GET", "/api/documents") or []
    if search:
        documents = [d for d in documents if search.lower() in d["filename"].lower()]
    if not documents:
        st.info("No documents found.")
    for doc in documents:
        c1, c2, c3 = st.columns([5, 2, 1])
        with c1:
            st.markdown(f"<div class='card'><b>{doc['filename']}</b><br>{doc['file_type'].upper()} • {doc['file_size']/1024:.1f} KB • <span class='status-{doc['status']}'>{doc['status']}</span></div>", unsafe_allow_html=True)
        with c3:
            if st.button("Delete", key=f"delete-{doc['id']}"):
                if api("DELETE", f"/api/documents/{doc['id']}"):
                    st.rerun()

elif page in {"Semesters", "Subjects"}:
    st.title(page)
    if page == "Semesters":
        name = st.text_input("Semester name", placeholder="Semester 1")
        if st.button("Add semester", type="primary"):
            if name and api("POST", "/api/semesters", json={"semester_name": name}):
                st.success("Semester added")
                st.rerun()
        for row in api("GET", "/api/semesters") or []:
            c1, c2 = st.columns([5, 1])
            c1.markdown(f"<div class='card'>{row['semester_name']}</div>", unsafe_allow_html=True)
            if c2.button("Delete", key=f"s-{row['id']}"):
                if api("DELETE", f"/api/semesters/{row['id']}"):
                    st.rerun()
    else:
        semesters = api("GET", "/api/semesters") or []
        if semesters:
            semester = st.selectbox("Semester", semesters, format_func=lambda r: r["semester_name"])
            name = st.text_input("Subject name", placeholder="Data Structures")
            if st.button("Add subject", type="primary"):
                if name and api("POST", "/api/subjects", json={"semester_id": semester["id"], "subject_name": name}):
                    st.success("Subject added")
                    st.rerun()
            for row in api("GET", "/api/subjects") or []:
                if row["semester_id"] == semester["id"]:
                    st.markdown(f"<div class='card'>{row['subject_name']}</div>", unsafe_allow_html=True)
        else:
            st.info("Create a semester first.")

elif page == "AI Study Assistant":
    st.title("AI Study Assistant")
    if "chat_session" not in st.session_state:
        st.session_state.chat_session = uuid.uuid4().hex
    semester_id, subject_id = semester_subject_inputs()
    history = api("GET", f"/api/chat/history?session_id={st.session_state.chat_session}") or []
    for message in history:
        st.markdown(f"<div class='chat-user'>{message['question']}</div>", unsafe_allow_html=True)
        st.markdown(f"<div class='chat-ai'>{message['answer']}</div>", unsafe_allow_html=True)
        for source in message.get("sources", []):
            page_text = f", page {source['page']}" if source.get("page") not in (None, -1) else ""
            st.markdown(f"<div class='source'>Source: {source['filename']}{page_text}</div>", unsafe_allow_html=True)
    question = st.chat_input("Ask about your study materials")
    if question:
        result = api("POST", "/api/chat", json={
            "question": question, "session_id": st.session_state.chat_session,
            "semester_id": semester_id, "subject_id": subject_id,
        })
        if result:
            st.rerun()

elif page == "Chat History":
    st.title("Chat History")
    history = api("GET", "/api/chat/history?session_id=default") or []
    if not history:
        st.info("No chat history yet.")
    for item in history:
        with st.expander(item["question"][:80]):
            st.write(item["answer"])

elif page == "Profile":
    st.title("Profile")
    profile = api("GET", "/api/profile") or {}
    st.markdown(f"<div class='card'><h3>{profile.get('name')}</h3><p>{profile.get('email')}</p><p>Role: {profile.get('role','student').title()}</p></div>", unsafe_allow_html=True)

elif page == "Admin Dashboard":
    st.title("Admin Dashboard")
    stats = api("GET", "/api/admin/stats") or {}
    for label, key in [("Users","users"), ("Students","students"), ("Documents","documents"),
                       ("Completed","completed"), ("Failed","failed"), ("Chat messages","chat_messages")]:
        st.metric(label, stats.get(key, 0))

elif page == "Users":
    st.title("Users management")
    users = api("GET", "/api/admin/users") or []
    for user in users:
        c1, c2, c3 = st.columns([4, 2, 2])
        c1.write(f"{user['name']}  •  {user['email']}")
        role = c2.selectbox("Role", ["student", "admin"], index=0 if user["role"] == "student" else 1, key=f"role-{user['id']}", label_visibility="collapsed")
        if c3.button("Update", key=f"update-{user['id']}"):
            if api("PATCH", f"/api/admin/users/{user['id']}/role?role={role}"):
                st.success("Role updated")
                st.rerun()

elif page == "AI Configuration":
    st.title("AI Model Configuration")
    config = api("GET", "/api/admin/config") or {}
    provider = st.selectbox("Provider", ["ollama", "groq", "openai"],
                            index=["ollama","groq","openai"].index(config.get("provider","ollama")))
    model = st.text_input("Model", value=config.get("model_name","gemma2:2b"))
    temperature = st.slider("Temperature", 0.0, 2.0, float(config.get("temperature",0.2)), 0.1)
    max_tokens = st.number_input("Max tokens", 64, 32768, int(config.get("max_tokens",1024)), 64)
    if st.button("Save configuration", type="primary"):
        result = api("PUT", "/api/admin/config", json={"provider":provider, "model_name":model,
                                                       "temperature":temperature, "max_tokens":max_tokens})
        if result:
            st.success("AI configuration saved")

elif page in {"Documents", "Vector Settings", "System Health"}:
    st.title(page)
    if page == "Documents":
        stats = api("GET", "/api/admin/stats") or {}
        st.metric("Total documents", stats.get("documents",0))
        st.metric("Processing failures", stats.get("failed",0))
    elif page == "Vector Settings":
        st.info("ChromaDB persistent collection: studypal_documents")
        st.code("Chunk size: 900 characters\nOverlap: 150 characters\nEmbedding: local hash embeddings")
    else:
        health = api("GET", "/api/health")
        st.success("Backend healthy" if health else "Backend unavailable")
