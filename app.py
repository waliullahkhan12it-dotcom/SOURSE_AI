import os
import re
import sqlite3
import hashlib
from datetime import datetime
from pathlib import Path

import streamlit as st
from pypdf import PdfReader
from docx import Document

DB_PATH = Path("notebooklm_starter.db")
st.set_page_config(page_title="StudySpace AI", page_icon="📚", layout="wide")

# ---------- Database ----------
def db():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with db() as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS notebooks (
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
            created_at TEXT NOT NULL)""")
        conn.execute("""CREATE TABLE IF NOT EXISTS sources (
            id INTEGER PRIMARY KEY AUTOINCREMENT, notebook_id INTEGER NOT NULL,
            name TEXT NOT NULL, content TEXT NOT NULL, digest TEXT NOT NULL,
            added_at TEXT NOT NULL, UNIQUE(notebook_id, digest))""")
        conn.execute("""CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT, notebook_id INTEGER NOT NULL,
            role TEXT NOT NULL, content TEXT NOT NULL, created_at TEXT NOT NULL)""")
        conn.execute("""CREATE TABLE IF NOT EXISTS notes (
            id INTEGER PRIMARY KEY AUTOINCREMENT, notebook_id INTEGER NOT NULL,
            content TEXT NOT NULL, created_at TEXT NOT NULL)""")

def rows(query, params=()):
    with db() as conn:
        return conn.execute(query, params).fetchall()

def run(query, params=()):
    with db() as conn:
        cur = conn.execute(query, params)
        conn.commit()
        return cur.lastrowid

init_db()

# ---------- Document extraction and retrieval ----------
def extract_text(upload):
    suffix = Path(upload.name).suffix.lower()
    if suffix == ".pdf":
        reader = PdfReader(upload)
        pages = []
        for i, page in enumerate(reader.pages, start=1):
            txt = page.extract_text() or ""
            if txt.strip():
                pages.append(f"[Page {i}]\n{txt}")
        return "\n\n".join(pages)
    if suffix == ".docx":
        doc = Document(upload)
        return "\n".join(p.text for p in doc.paragraphs if p.text.strip())
    if suffix in (".txt", ".md"):
        return upload.getvalue().decode("utf-8", errors="ignore")
    raise ValueError("Supported formats: PDF, DOCX, TXT, and Markdown.")

def split_chunks(text, size=1100, overlap=150):
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return []
    chunks, start = [], 0
    while start < len(text):
        end = min(start + size, len(text))
        chunks.append(text[start:end])
        if end == len(text):
            break
        start = max(end - overlap, start + 1)
    return chunks

def retrieve(question, source_rows, limit=5):
    terms = set(re.findall(r"[a-zA-Z0-9]{3,}", question.lower()))
    found = []
    for source in source_rows:
        for idx, chunk in enumerate(split_chunks(source["content"])):
            words = set(re.findall(r"[a-zA-Z0-9]{3,}", chunk.lower()))
            score = len(terms & words) / max(len(terms), 1)
            if score > 0:
                found.append((score, source["name"], idx + 1, chunk))
    found.sort(key=lambda item: item[0], reverse=True)
    return found[:limit]

# ---------- AI providers ----------
def generate_ai(prompt, provider, model, gemini_key, groq_key):
    if provider == "Gemini":
        if not gemini_key:
            raise ValueError("Enter your Gemini API key in the sidebar.")
        from google import genai
        client = genai.Client(api_key=gemini_key)
        response = client.models.generate_content(model=model, contents=prompt)
        return response.text or "The model returned an empty response."
    if not groq_key:
        raise ValueError("Enter your Groq API key in the sidebar.")
    from groq import Groq
    client = Groq(api_key=groq_key)
    response = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.3,
    )
    return response.choices[0].message.content

# ---------- Sidebar ----------
st.title("📚 StudySpace AI")
st.caption("A source-grounded study notebook inspired by AI research notebooks.")

with st.sidebar:
    st.header("AI settings")
    provider = st.selectbox("AI provider", ["Gemini", "Groq"])
    gemini_key = st.text_input("Gemini API key", type="password",
                               value=st.secrets.get("GEMINI_API_KEY", "") if hasattr(st, "secrets") else "")
    groq_key = st.text_input("Groq API key", type="password",
                             value=st.secrets.get("GROQ_API_KEY", "") if hasattr(st, "secrets") else "")
    if provider == "Gemini":
        model = st.text_input("Gemini model", "gemini-2.5-flash")
    else:
        model = st.text_input("Groq model", "llama-3.3-70b-versatile")
    st.divider()
    st.header("Your notebooks")
    with st.form("create_notebook", clear_on_submit=True):
        new_name = st.text_input("New notebook name", placeholder="e.g. Networking Lecture 1")
        create = st.form_submit_button("＋ Create notebook", use_container_width=True)
        if create:
            if new_name.strip():
                run("INSERT INTO notebooks(name, created_at) VALUES (?, ?)",
                    (new_name.strip(), datetime.now().isoformat(timespec="seconds")))
                st.rerun()
            else:
                st.warning("Enter a notebook name.")

notebooks = rows("SELECT * FROM notebooks ORDER BY id DESC")
if not notebooks:
    st.info("Create your first notebook in the left sidebar to get started.")
    st.stop()

labels = {f'{n["name"]}  (#{n["id"]})': n["id"] for n in notebooks}
selected_label = st.sidebar.selectbox("Open notebook", list(labels.keys()))
notebook_id = labels[selected_label]
notebook = next(n for n in notebooks if n["id"] == notebook_id)

# ---------- Notebook workspace ----------
st.subheader(f"Notebook: {notebook['name']}")
tab_sources, tab_chat, tab_study, tab_notes = st.tabs(
    ["📄 Sources", "💬 Chat", "🎓 Study tools", "📝 Notes"]
)

with tab_sources:
    st.markdown("Upload source documents. Text is extracted and stored locally in this app's SQLite database.")
    files = st.file_uploader(
        "Add PDF, DOCX, TXT, or Markdown files",
        type=["pdf", "docx", "txt", "md"],
        accept_multiple_files=True,
        key=f"upload_{notebook_id}",
    )
    if st.button("Add uploaded sources", key=f"add_{notebook_id}"):
        if not files:
            st.warning("Choose at least one file.")
        else:
            added, skipped = 0, 0
            for file in files:
                try:
                    content = extract_text(file)
                    if not content.strip():
                        st.warning(f"No readable text found in {file.name}. Scanned PDFs may need OCR.")
                        continue
                    digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
                    try:
                        run("""INSERT INTO sources(notebook_id,name,content,digest,added_at)
                               VALUES(?,?,?,?,?)""",
                            (notebook_id, file.name, content, digest,
                             datetime.now().isoformat(timespec="seconds")))
                        added += 1
                    except sqlite3.IntegrityError:
                        skipped += 1
                except Exception as exc:
                    st.error(f"Could not process {file.name}: {exc}")
            st.success(f"Added {added} source(s). Skipped {skipped} duplicate(s).")
            st.rerun()

    source_rows = rows("SELECT * FROM sources WHERE notebook_id=? ORDER BY id", (notebook_id,))
    if source_rows:
        for source in source_rows:
            with st.expander(f"📄 {source['name']}"):
                st.caption(f"Added {source['added_at']} · {len(source['content'])} characters")
                st.text(source["content"][:5000] + ("…" if len(source["content"]) > 5000 else ""))
                if st.button("Remove source", key=f"remove_{source['id']}"):
                    run("DELETE FROM sources WHERE id=?", (source["id"],))
                    st.rerun()
    else:
        st.info("No sources added yet.")

with tab_chat:
    source_rows = rows("SELECT * FROM sources WHERE notebook_id=? ORDER BY id", (notebook_id,))
    history = rows("SELECT * FROM messages WHERE notebook_id=? ORDER BY id", (notebook_id,))
    for message in history:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])

    question = st.chat_input("Ask a question about your uploaded sources…",
                             disabled=not bool(source_rows))
    if question:
        run("INSERT INTO messages(notebook_id,role,content,created_at) VALUES(?,?,?,?)",
            (notebook_id, "user", question, datetime.now().isoformat(timespec="seconds")))
        matches = retrieve(question, source_rows)
        if not matches:
            answer = "I could not find relevant information in the uploaded sources. Try asking with terms used in your documents."
        else:
            context = "\n\n".join(
                f"Source: {name} | Retrieved section {idx}\n{chunk}"
                for score, name, idx, chunk in matches
            )
            prompt = f"""You are a careful study assistant. Answer using ONLY the supplied source excerpts.
If the excerpts do not contain the answer, say that the sources do not provide enough information.
Do not invent citations. Cite each factual point using [Source: filename, section number].
Be clear and helpful.

SOURCE EXCERPTS:
{context}

QUESTION:
{question}
"""
            try:
                answer = generate_ai(prompt, provider, model, gemini_key, groq_key)
            except Exception as exc:
                answer = f"AI request failed: {exc}"
        run("INSERT INTO messages(notebook_id,role,content,created_at) VALUES(?,?,?,?)",
            (notebook_id, "assistant", answer, datetime.now().isoformat(timespec="seconds")))
        st.rerun()
    if st.button("Clear chat history", key=f"clear_chat_{notebook_id}"):
        run("DELETE FROM messages WHERE notebook_id=?", (notebook_id,))
        st.rerun()

with tab_study:
    source_rows = rows("SELECT * FROM sources WHERE notebook_id=? ORDER BY id", (notebook_id,))
    if not source_rows:
        st.info("Upload at least one source to use study tools.")
    else:
        tool = st.selectbox("Choose a study tool",
                            ["Summary", "Study guide", "Flashcards", "Quiz (MCQs)"])
        style = st.selectbox("Output length", ["Concise", "Detailed"])
        if st.button("Generate", key=f"generate_{notebook_id}"):
            combined = "\n\n".join(
                f"Source: {s['name']}\n{s['content'][:14000]}" for s in source_rows
            )
            instructions = {
                "Summary": "Summarize the key ideas, definitions, and conclusions.",
                "Study guide": "Create an organized study guide with headings, key terms, and important points.",
                "Flashcards": "Create 10 study flashcards in Question: / Answer: format.",
                "Quiz (MCQs)": "Create 10 multiple-choice questions with four options each, then give the correct answers and brief explanations at the end."
            }[tool]
            prompt = f"""Use only the source material below. Do not add unsupported facts.
{instructions}
Detail level: {style}.
Clearly state if source material is insufficient.

SOURCE MATERIAL:
{combined[:50000]}
"""
            try:
                result = generate_ai(prompt, provider, model, gemini_key, groq_key)
                st.markdown(result)
                run("INSERT INTO notes(notebook_id,content,created_at) VALUES(?,?,?)",
                    (notebook_id, f"{tool}\n\n{result}", datetime.now().isoformat(timespec="seconds")))
                st.success("Generated content was also saved in Notes.")
            except Exception as exc:
                st.error(f"Could not generate content: {exc}")

with tab_notes:
    st.markdown("Save your own notes for this notebook.")
    with st.form(f"note_form_{notebook_id}", clear_on_submit=True):
        note_text = st.text_area("Write a note", height=120)
        save_note = st.form_submit_button("Save note")
        if save_note:
            if note_text.strip():
                run("INSERT INTO notes(notebook_id,content,created_at) VALUES(?,?,?)",
                    (notebook_id, note_text.strip(), datetime.now().isoformat(timespec="seconds")))
                st.success("Note saved.")
                st.rerun()
            else:
                st.warning("Write something before saving.")
    saved_notes = rows("SELECT * FROM notes WHERE notebook_id=? ORDER BY id DESC", (notebook_id,))
    for note in saved_notes:
        with st.expander(note["created_at"]):
            st.markdown(note["content"])
            if st.button("Delete note", key=f"del_note_{note['id']}"):
                run("DELETE FROM notes WHERE id=?", (note["id"],))
                st.rerun()

st.divider()
st.caption("StudySpace AI is an independent learning project, not an official Google NotebookLM product.")
