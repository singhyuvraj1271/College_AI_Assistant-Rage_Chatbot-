# NIT Calicut Student Assistant

A Streamlit starter app for a college document Q&A chatbot, live RSS headlines, and locally stored announcements. It uses retrieval-augmented generation (RAG): document sections are indexed in a local Chroma database, then relevant sections are sent to an LLM to answer with source references.

## Run locally

1. Install Python 3.10 or newer.
2. Open a terminal in this project folder (`College_AI_Rage_Chatbot`).
3. Create and activate a virtual environment:

   **Windows PowerShell**
   ```powershell
   py -m venv .venv
   .venv\Scripts\Activate.ps1
   ```

   **macOS / Linux**
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```

4. Install dependencies and start the app:
   ```bash
   python -m pip install -r requirements.txt
   streamlit run app.py
   ```
5. Streamlit prints a local address (usually `http://localhost:8501`) to open in your browser.
6. Enter a Google Gemini API key in the sidebar and upload NITC notices/course materials/syllabus PDFs or text files. The app builds or refreshes the searchable vector store automatically when uploaded files change. Then use **Ask NITC** for questions, summaries, or document-based guidance. Create a key in [Google AI Studio](https://aistudio.google.com/apikey).

News feeds and announcement viewing/editing do not require an API key. Announcements are saved to `data/announcements.json`; uploaded files are kept under `data/documents/`; versioned local search indexes are stored under `data/vector_stores/`.

## Updating the project later

- **College knowledge:** add or replace PDF/TXT/Markdown files through the sidebar; changed files are automatically re-indexed. Remove obsolete files from `data/documents/`, then click **Rebuild document knowledge base**. If results seem stale, stop the app, delete `data/vector_stores/` and `data/index_manifest.json`, restart, and upload or rebuild again.
- **Document-specific questions:** use **Search within these documents** above the chat input to select a single file or a subset. Each answer lists the retrieved source pages, and the expandable evidence section shows the exact text supplied to Gemini.
- **News sources:** edit `config/news_feeds.json` (each item has a display name and RSS URL).
- **Announcements:** use the Manage announcements tab, or edit `data/announcements.json` directly. This first version has no login, so run it only on a trusted computer/network and treat announcement publishing as an admin-only action.
- **Answer model:** the app uses `gemini-3.5-flash-lite` for fast answers. Change the model in `app.py` if you need another Gemini model enabled for your API account.

## Notes

- Use current, official NITC documents and verify dates or policies before acting on chatbot answers. The assistant is instructed to state when the uploaded sources do not answer a question.
- Keep API keys out of source files and public repositories. For a local environment you can set `GOOGLE_API_KEY` before starting Streamlit; otherwise enter it in the sidebar each session.
- This is a local prototype. For a public deployment, add authentication and role-based publishing, secure secret storage, backups, monitoring, and a proper database before inviting students to use it.
