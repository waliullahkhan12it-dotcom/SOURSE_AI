# StudySpace AI — NotebookLM-inspired starter

A small Streamlit application for creating notebooks, uploading documents, asking source-grounded questions, and generating study materials with Gemini or Groq.

## Included in this starter

- Create and switch between multiple notebooks.
- Upload PDF, DOCX, TXT, and Markdown sources.
- Extract and store source text in SQLite.
- Ask questions about uploaded sources.
- Generate summaries, study guides, flashcards, and MCQ quizzes.
- Save personal notes and generated study materials.
- Choose Gemini or Groq as the AI provider.

This is an independent learning project inspired by the general workflow of AI notebook tools. It is not affiliated with Google and does not reproduce every NotebookLM feature. Audio overviews, mind maps, website ingestion, and advanced semantic/vector retrieval are not included in this starter.

## 1. Run locally on Windows

Install Python 3.10 or newer. Open PowerShell in this project folder.

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
streamlit run app.py
```

If PowerShell blocks activation, use:

```powershell
.venv\Scripts\activate.bat
```

## 2. Add an AI API key

You can enter the key in the app's sidebar. For local private configuration, create:

`.streamlit/secrets.toml`

Example:

```toml
GEMINI_API_KEY = "paste-your-gemini-key-here"
GROQ_API_KEY = "paste-your-groq-key-here"
```

Never commit `secrets.toml` or real API keys to GitHub.

Get API keys from the official provider dashboards:
- Gemini: https://aistudio.google.com/app/apikey
- Groq: https://console.groq.com/keys

## 3. Upload to GitHub

Create a new empty repository on GitHub. Then run these commands in this folder:

```powershell
git init
git add app.py requirements.txt README.md .gitignore
git commit -m "Initial StudySpace AI app"
git branch -M main
git remote add origin https://github.com/YOUR-USERNAME/YOUR-REPOSITORY.git
git push -u origin main
```

Replace the URL with your own repository URL.

## 4. Deploy with Streamlit Community Cloud

1. Sign in at https://share.streamlit.io/
2. Choose **Create app** and connect your GitHub account.
3. Select your repository, branch `main`, and main file `app.py`.
4. In the app's **Advanced settings / Secrets**, add the keys in TOML format:

```toml
GEMINI_API_KEY = "your-gemini-key"
GROQ_API_KEY = "your-groq-key"
```

5. Deploy.

The SQLite database is local to the running app environment. For a production multi-user deployment, use managed persistent storage/database instead of relying on the local SQLite file.

## Notes and limitations

- PDF extraction works for text-based PDFs. Scanned image-only PDFs need OCR, which is not included.
- Retrieval uses a simple keyword-overlap method. It is a starter implementation, not a full embedding-based RAG pipeline.
- Citations identify the source file and retrieved section. Exact PDF page-level citation mapping is not guaranteed for all documents.
- Keep API keys private. Do not paste them into source code or commit them to GitHub.
