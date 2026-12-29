import json
import hashlib
import os
import uuid
from datetime import datetime
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).parent
DOCS = ROOT / "data" / "documents"
DB_ROOT = ROOT / "data" / "vector_stores"
ANNOUNCEMENTS = ROOT / "data" / "announcements.json"
INDEX_MANIFEST = ROOT / "data" / "index_manifest.json"
DOCS.mkdir(parents=True, exist_ok=True)
DB_ROOT.mkdir(parents=True, exist_ok=True)

def active_database():
    try:
        entry = json.loads(INDEX_MANIFEST.read_text(encoding="utf-8"))
        path = DB_ROOT / entry["database"]
        return path if path.is_dir() else None
    except (OSError, json.JSONDecodeError, KeyError):
        return None

st.set_page_config(page_title="NITC Student Assistant", page_icon="🎓", layout="wide")
st.title("🎓 NIT Calicut Student Assistant")
st.caption("Ask questions about uploaded college documents, browse news, and view announcements.")

with st.sidebar:
    st.header("Setup")
    api_key = st.text_input("Google Gemini API key", type="password", value=os.getenv("GOOGLE_API_KEY", ""), help="Used for Gemini embeddings and AI answers. Kept in this session unless you save it in your environment.")
    st.caption("Add a Gemini API key to enable document search and generated answers. News and announcements work without one.")
    st.divider()
    st.subheader("Add college documents")
    uploads = st.file_uploader("PDF, TXT, or Markdown", type=["pdf", "txt", "md"], accept_multiple_files=True)
    if uploads:
        for upload in uploads:
            target = DOCS / Path(upload.name).name
            if not target.exists() or target.read_bytes() != upload.getvalue():
                target.write_bytes(upload.getvalue())

    def get_document_files():
        return sorted(p for p in DOCS.iterdir() if p.is_file() and p.suffix.lower() in {".pdf", ".txt", ".md"})

    existing_files = get_document_files()
    if existing_files:
        st.caption("Documents available to the assistant:")
        for path in existing_files:
            st.write(f"• {path.name}")
        remove_name = st.selectbox("Remove a document", ["— Select —"] + [p.name for p in existing_files], key="remove_doc")
        if remove_name != "— Select —" and st.button("Remove selected document"):
            (DOCS / remove_name).unlink(missing_ok=True)
            st.rerun()

    def documents_fingerprint():
        digest = hashlib.sha256()
        for file in sorted(DOCS.iterdir()):
            if file.is_file() and file.suffix.lower() in {".pdf", ".txt", ".md"}:
                digest.update(file.name.encode())
                digest.update(file.read_bytes())
        return digest.hexdigest()

    def index_documents(force=False):
        files = [p for p in DOCS.iterdir() if p.is_file() and p.suffix.lower() in {".pdf", ".txt", ".md"}]
        if not files:
            return False
        fingerprint = documents_fingerprint()
        try:
            previous = json.loads(INDEX_MANIFEST.read_text()).get("fingerprint") if INDEX_MANIFEST.exists() else None
        except (json.JSONDecodeError, OSError):
            previous = None
        current_db = active_database()
        if not force and fingerprint == previous and current_db:
            return True
        from langchain_community.document_loaders import PyPDFLoader, TextLoader
        from langchain_text_splitters import RecursiveCharacterTextSplitter
        from langchain_google_genai import GoogleGenerativeAIEmbeddings
        from langchain_community.vectorstores import Chroma

        docs = []
        for file in files:
            if file.suffix.lower() == ".pdf":
                docs.extend(PyPDFLoader(str(file)).load())
            else:
                docs.extend(TextLoader(str(file), encoding="utf-8").load())
        if not docs:
            return False
        chunks = RecursiveCharacterTextSplitter(chunk_size=900, chunk_overlap=150).split_documents(docs)
        database_name = f"{fingerprint[:16]}-{uuid.uuid4().hex[:8]}"
        database_path = DB_ROOT / database_name
        Chroma.from_documents(chunks, GoogleGenerativeAIEmbeddings(model="models/gemini-embedding-001", google_api_key=api_key), persist_directory=str(database_path))
        INDEX_MANIFEST.write_text(json.dumps({"fingerprint": fingerprint, "database": database_name}, indent=2), encoding="utf-8")
        st.success(f"Knowledge base ready: indexed {len(files)} document(s) into {len(chunks)} searchable sections.")
        return True

    if not api_key:
        st.info("Enter your Gemini API key to automatically build the searchable knowledge base for uploaded documents.")
    elif any(p.is_file() and p.suffix.lower() in {".pdf", ".txt", ".md"} for p in DOCS.iterdir()):
        try:
            with st.spinner("Preparing documents for student questions…"):
                index_documents()
        except Exception as exc:
            st.error(f"Could not build the document knowledge base: {exc}")
    if st.button("Rebuild document knowledge base", use_container_width=True, disabled=not api_key):
        try:
            with st.spinner("Rebuilding searchable documents…"):
                index_documents(force=True)
        except Exception as exc:
            st.error(f"Could not build the document knowledge base: {exc}")

tabs = st.tabs(["Ask NITC", "News", "Announcements", "Manage announcements"])
with tabs[0]:
    st.subheader("Ask a question")
    available_sources = get_document_files()
    selected_sources = st.multiselect(
        "Search within these documents",
        options=[p.name for p in available_sources],
        default=[p.name for p in available_sources],
        help="Choose one PDF when you want the answer to use only that document.",
    )
    question = st.chat_input("For example: What is the exam schedule in the uploaded notice?")
    if question:
        if not api_key:
            st.info("Add your Gemini API key in the sidebar to ask questions about college documents.")
        elif not active_database():
            st.info("Upload at least one PDF, TXT, or Markdown document in the sidebar. It will be indexed automatically.")
        else:
            try:
                from langchain_community.vectorstores import Chroma
                from langchain_google_genai import ChatGoogleGenerativeAI, GoogleGenerativeAIEmbeddings
                from langchain_core.prompts import ChatPromptTemplate

                store = Chroma(persist_directory=str(active_database()), embedding_function=GoogleGenerativeAIEmbeddings(model="models/gemini-embedding-001", google_api_key=api_key))
                if not selected_sources:
                    st.info("Select at least one document above so I know which files to use.")
                    st.stop()
                source_paths = [str(DOCS / name) for name in selected_sources]
                matches = store.similarity_search(question, k=5, filter={"source": {"$in": source_paths}})
                if not matches:
                    st.info("I could not find matching text in the selected documents. Try rephrasing the question or rebuilding the knowledge base.")
                    st.stop()
                source_pages = sorted({(Path(d.metadata.get("source", "document")).name, d.metadata.get("page")) for d in matches})
                context = "\n\n".join(f"[Source: {Path(d.metadata.get('source','document')).name}, page {d.metadata.get('page','?')}]\n{d.page_content}" for d in matches)
                prompt = ChatPromptTemplate.from_messages([
                    ("system", "You are a document assistant. Answer only using the supplied excerpts. Treat the question as referring to the selected file(s), and never use outside knowledge to fill gaps. Do not invent document titles, filenames, page numbers, dates, or facts. If the excerpts do not answer the question, say that you could not find the answer in the selected documents. Provide summaries and step-by-step guidance only when supported by the excerpts. Do not write source citations; the application will show the retrieved source pages separately."),
                    ("human", "Question: {question}\n\nCollege document context:\n{context}")])
                answer = (prompt | ChatGoogleGenerativeAI(model="gemini-3.5-flash-lite", google_api_key=api_key, temperature=0)).invoke({"question": question, "context": context}).content
                st.markdown(answer)
                st.caption("Retrieved from: " + "; ".join(f"{name}, page {page + 1 if isinstance(page, int) else '—'}" for name, page in source_pages))
                with st.expander("Check the text used for this answer"):
                    for document in matches:
                        page = document.metadata.get("page")
                        page_label = page + 1 if isinstance(page, int) else "—"
                        st.markdown(f"**{Path(document.metadata.get('source', 'document')).name} · page {page_label}**")
                        st.write(document.page_content)
            except Exception as exc:
                message = str(exc)
                if "404" in message or "not found" in message.lower() or "no longer available" in message.lower():
                    st.error("The Gemini model configured for answers is unavailable to this API key. Check the model name in app.py or choose a model enabled for your Google AI Studio project.")
                else:
                    st.error(f"Could not answer this question: {message}")

with tabs[1]:
    st.subheader("Technology, education & current affairs")
    st.caption("News headlines are fetched live from configurable RSS feeds. Verify important details at the publisher.")
    feeds_path = ROOT / "config" / "news_feeds.json"
    feeds = json.loads(feeds_path.read_text())
    if st.button("Refresh news"):
        st.session_state["refresh_news"] = True
    try:
        import feedparser
        for feed in feeds:
            parsed = feedparser.parse(feed["url"])
            with st.expander(feed["name"], expanded=True):
                if not parsed.entries:
                    st.write("No headlines available right now.")
                for item in parsed.entries[:8]:
                    st.markdown(f"- [{item.get('title', 'Untitled')}]({item.get('link', '#')})")
    except Exception as exc:
        st.warning(f"News could not be loaded. Check your connection and feed settings. Details: {exc}")

def read_announcements():
    if not ANNOUNCEMENTS.exists():
        return []
    try:
        return json.loads(ANNOUNCEMENTS.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []

with tabs[2]:
    st.subheader("Academic announcements")
    announcements = sorted(read_announcements(), key=lambda a: a.get("created_at", ""), reverse=True)
    if not announcements:
        st.info("No announcements have been added yet. Use Manage announcements to add one.")
    for item in announcements:
        st.markdown(f"### {item['title']}")
        st.caption(f"{item.get('category', 'General')} · {item.get('date', '')}")
        st.write(item["body"])
        if item.get("link"):
            st.markdown(f"[More information]({item['link']})")
        st.divider()

with tabs[3]:
    st.subheader("Add an announcement")
    with st.form("announcement_form", clear_on_submit=True):
        title = st.text_input("Title")
        category = st.selectbox("Category", ["Academic", "Examinations", "Placements", "General"])
        date = st.date_input("Relevant date")
        body = st.text_area("Details")
        link = st.text_input("Optional official link")
        submit = st.form_submit_button("Publish announcement")
    if submit:
        if not title.strip() or not body.strip():
            st.error("Please enter a title and details.")
        else:
            items = read_announcements()
            items.append({"title": title.strip(), "category": category, "date": date.isoformat(), "body": body.strip(), "link": link.strip(), "created_at": datetime.now().isoformat(timespec="seconds")})
            ANNOUNCEMENTS.write_text(json.dumps(items, indent=2, ensure_ascii=False), encoding="utf-8")
            st.success("Announcement published.")
            st.rerun()
