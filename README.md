# 📚 Islamic Textual Guidance

**Ask an English question → get a factual answer with citations from the classical Arabic Waqfeya library.**

A Retrieval-Augmented Generation (RAG) system that searches a curated corpus of Islamic jurisprudence (Fiqh) and Islamic history books and answers questions in English, with every answer linked back to the source book, author, and paragraph.

Powered by **DeepSeek** (LLMs), **Ollama** (embeddings), **Qdrant** (vector search), **LangChain** (orchestration), **FastAPI** (backend), and **Gradio** (chat UI).

---

## ✨ What it does

1. You type a question in **English**.
2. A *creative* LLM translates it into **3–5 Arabic search queries** (synonyms, legal terms, alternate phrasings).
3. Each query runs against a **Qdrant** vector database built from thousands of classical Arabic books.
4. Results are **deduplicated**, **scored**, and **filtered** (cosine similarity > 0.6).
5. A *factual* LLM reads the retrieved Arabic passages and writes a concise **English answer**, quoting the original Arabic for Quranic verses and Hadith.
6. Every response includes a **source list** (book title, author, paragraph number).

---

## 🏗️ Architecture

```
┌──────────────┐      ┌──────────────────┐      ┌─────────────────┐
│  Gradio UI   │─────▶│  FastAPI /chat   │─────▶│  DeepSeek API   │
│  (port 7860) │      │   (port 8000)    │      │  creative+factual│
└──────────────┘      └────────┬─────────┘      └─────────────────┘
                               │
                    ┌──────────▼──────────┐      ┌─────────────────┐
                    │  Qdrant Vector DB   │◀────▶│     Ollama      │
                    │   (port 6333)       │      │  bge-m3 embed   │
                    │ collection:         │      │  (port 11434)   │
                    │ islamic_waqfeya     │      └─────────────────┘
                    └─────────────────────┘
```

---

## 📋 Prerequisites

- **Docker** ≥ 24 and **Docker Compose** ≥ 2.20
- A **DeepSeek API key** — [get one here](https://platform.deepseek.com/)
- ~10 GB free disk (models + snapshot)
- At least **8 GB RAM** (16 GB recommended)

---

## 🚀 Quick Start (Docker — Recommended)

### 1. Clone the repository

```bash
git clone https://github.com/YOUR_GITHUB_USERNAME/Islamic-textual-guidance-powered-by-huggingface-.git
cd Islamic-textual-guidance-powered-by-huggingface-
```

### 2. Create your `.env` file

```bash
cp .env.example .env
```

Open `.env` and set your DeepSeek key:

```env
DEEPSEEK_API_KEY=sk-your-real-key-here
```

Leave everything else as-is unless you know you need to change it.

### 3. Populate the vector database — pick **one** of two paths

The `islamic_waqfeya` collection must be populated before the API can answer questions. You have two options:

---

#### 🟢 **Path A — Fast (recommended): Restore the prebuilt snapshot (~6 GB)**

The snapshot is a fully populated Qdrant collection built from thousands of books. Restoring it takes **10–30 minutes** of download + upload.

**1. Download the snapshot:**

> **[⬇️ Download the Qdrant Snapshot (6 GB)](https://drive.google.com/file/d/1eOqffumOp9o2lsQXCnbcIDOQI7bg2cJH/view?usp=drive_link)**

**2. Start the stack:**

```bash
docker compose up --build
```

The first run pulls `bge-m3` (~1.2 GB) inside the Ollama container. Wait until you see Ollama finish pulling the model.

**3. 🔁 Restart once** — the app service may start before Ollama has finished loading the model:

```bash
docker compose restart
```

**4. Upload the snapshot** into Qdrant via the dashboard at **http://localhost:6333/dashboard**:

- Click **Collections** → **Upload Snapshot**
- Select the `.snapshot` file you downloaded
- **Confirm the collection is named exactly `islamic_waqfeya`** — the app looks it up by that name

Or from the CLI:

```bash
curl -X POST 'http://localhost:6333/collections/islamic_waqfeya/snapshots/upload' \
  -F 'snapshot=@/path/to/islamic_waqfeya.snapshot'
```

**5. Verify the upload:**

```bash
curl -s http://localhost:6333/collections/islamic_waqfeya | grep -o '"points_count":[0-9]*'
# Expect: "points_count":<large number>   (typically > 1,000,000)
```

If it shows `"points_count":0`, the snapshot did not load or the collection name is wrong.

---

#### 🟡 **Path B — Slow: Ingest from scratch**

Use this path if you don't want the snapshot, or want to start with a smaller / custom subset of books.

> ⚠️ **Ingestion is heavy.** Expect **5–10 days on CPU**, or **8–15 hours on a GPU-backed machine**, to ingest the full target library. Do not use this path if you're in a hurry.

**1. Make sure the processed-books log exists as a *file* (not a directory):**

```bash
touch processed_waqfeya_books.log
```

> This prevents the classic Docker gotcha where the bind-mount creates a *directory* with the same name, which crashes the ingestion mid-book.

**2. Start the stack:**

```bash
docker compose up --build
```

**3. 🔁 Restart once** to ensure Ollama has loaded `bge-m3`:

```bash
docker compose restart
```

**4. Run the ingestion command:**

```bash
docker compose exec app python app_api.py --ingest
```

This will:

- Connect to Qdrant and **create the `islamic_waqfeya` collection** automatically (empty, 1024-dim)
- Load the HuggingFace dataset `ieasybooks-org/waqfeya-library`
- Filter to 12 target categories (`الفرائض`, `الفقه العام`, `الفقه الحنفي`, `التاريخ الإسلامي`, etc.)
- Download each book's `.docx`, split into paragraphs, embed with `bge-m3`, and add to Qdrant
- Record each finished book in `processed_waqfeya_books.log` so re-runs are **incremental**

Run it inside the container so it can reach Qdrant and Ollama by their service hostnames. If you'd rather run it outside Docker, use `python ingest.py` after configuring `.env` for local service URLs.

**5. Verify:**

```bash
curl -s http://localhost:6333/collections/islamic_waqfeya | grep -o '"points_count":[0-9]*'
```

The count grows with every book. You can stop ingestion (`Ctrl+C`) at any time — already-ingested books are logged and skipped on the next run.

**6. When the collection is populated enough, start the API normally:**

```bash
docker compose restart app
```

---

### 4. Open the apps

| Service | URL |
|---|---|
| 💬 Gradio UI | http://localhost:7860 |
| 📘 FastAPI docs | http://localhost:8000/docs |
| 📊 Qdrant dashboard | http://localhost:6333/dashboard |

Try your first question:

> *"What is the ruling on fasting for a traveler?"*

---

## ⚙️ Configuration

All settings are read from `.env` (which Docker Compose loads automatically).

| Variable | Default | Purpose |
|---|---|---|
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Ollama server URL |
| `EMBEDDING_MODEL` | `bge-m3:latest` | Embedding model — **must match the snapshot's dimension (1024)** |
| `DEEPSEEK_API_KEY` | — | **Required.** DeepSeek API key |
| `DEEPSEEK_MODEL_CREATIVE` | `deepseek-chat` | LLM used for query generation |
| `DEEPSEEK_MODEL_FACTUAL` | `deepseek-chat` | LLM used for final answers |
| `QDRANT_URL` | `http://localhost:6333` | Qdrant server URL |
| `COLLECTION_NAME` | `islamic_waqfeya` | **Must match the snapshot's collection name** |
| `PROCESSED_BOOKS_LOG` | `processed_waqfeya_books.log` | Incremental ingestion log |
| `API_URL` | `http://localhost:8000/chat` | Where Gradio sends requests |

> 🔐 **Never commit your real `.env`.** Only `.env.example` should be tracked by git.

---

## 🖥️ Manual Installation (No Docker)

If you'd rather run services directly on your host:

```bash
# 1. Qdrant
docker run -p 6333:6333 -v $(pwd)/qdrant_storage:/qdrant/storage qdrant/qdrant

# 2. Ollama (in a second terminal)
ollama serve
ollama pull bge-m3

# 3. Python environment
python -m venv .venv
source .venv/bin/activate       # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# 4a. Either restore the snapshot into Qdrant
curl -X POST 'http://localhost:6333/collections/islamic_waqfeya/snapshots/upload' \
  -F 'snapshot=@/path/to/islamic_waqfeya.snapshot'

# 4b. Or populate from scratch (hours to days)
python app_api.py --ingest

# 5. Run the backend and UI in two terminals
python app_api.py --host 0.0.0.0 --port 8000
python gradio_api.py
```

---

## 📥 Notes on Ingestion

### ⏱️ Time & resource expectations

| Setup | Books / hour | Full library |
|---|---|---|
| CPU (8 cores) | ~15–30 | **~5–10 days** |
| GPU (RTX 3090) | ~300–600 | ~8–15 h |
| Snapshot upload | — | ~10–30 min |

**Use the snapshot as your base.** Ingest only if you want to add books or customize the corpus.

### 📁 Reference implementation

`ingest.py` is a standalone script that mirrors the ingestion logic exposed via `app_api.py --ingest`. It's provided as a **reference / alternative entry point** for anyone who wants to run ingestion without the rest of the API module. The two produce the same Qdrant output — you don't need `ingest.py` if you already use `app_api.py --ingest`.

### ⚠️ Gotchas before you ingest

1. **Log file must exist as a file** — Docker will create a *directory* named `processed_waqfeya_books.log` if the host file is missing, silently breaking the script mid-book. Fix: `touch processed_waqfeya_books.log` before starting.
2. **Collection dimension must match** — if `islamic_waqfeya` was already created with a different embedding model, delete it in the Qdrant dashboard before re-ingesting.
3. **Watch the first book** — if you see `IsADirectoryError` or dimension errors, revisit the two notes above.
4. **Duplicates on crash** — a run that fails mid-book will re-ingest that book on the next run. Paragraphs from the failed attempt may appear as duplicates. Use stable point IDs in a future version if this becomes a problem.
5. **Category names are brittle** — if the upstream Waqfeya dataset renames a category, it will silently return 0 books for that category. Watch the "Found N total books" line and sanity-check it.

---

## 📡 API Reference

### `POST /chat`

**Request**

```json
{
  "question": "What is the ruling on fasting for a traveler?"
}
```

**Response** — `application/x-ndjson`, streamed:

```json
{"type":"token","data":"According to"}
{"type":"token","data":" the majority"}
{"type":"sources","data":"\n\n---\n**Retrieved Sources :**\n..."}
```

Line types:

| `type` | Meaning |
|---|---|
| `token` | A token of the streaming answer |
| `sources` | Final block with book / author / paragraph info |
| `error` | An error message |

### `GET /`

Health/status check.

---

## 📁 Project Structure

```
.
├── app_api.py              # FastAPI server + RAG chain + ingestion (via --ingest)
├── gradio_api.py           # Gradio chat UI
├── ingest.py               # Standalone ingestion script (reference implementation)
├── config.py               # Shared config loader (used by ingest.py)
├── vector_store_utils.py   # Shared Qdrant/embedding helpers (used by ingest.py)
├── pull_model.sh           # Ollama model bootstrap
├── docker-compose.yml
├── requirements.txt
├── .env.example
├── .gitignore
└── README.md
```

---

## 🐞 Troubleshooting

| Symptom | Fix |
|---|---|
| API says `RAG Chain is not initialized` | Wait for models to load, then check `docker compose logs app` |
| `Could not connect to Qdrant` | Confirm Qdrant is up: `docker compose ps` |
| Every answer is *"I am sorry, I could not find…"* | **Collection is empty** — restore the snapshot (Path A) or run ingestion (Path B). Verify with the `points_count` command above |
| Dimension-mismatch errors on `/chat` | The snapshot was built for `bge-m3` (1024-dim). Don't change `EMBEDDING_MODEL` |
| Ollama embedding timeout | First run pulls ~1.2 GB. Ensure Docker has ≥ 4 GB RAM |
| Snapshot upload fails at 6 GB | Use the `curl` CLI instead of the browser UI |
| `IsADirectoryError` during ingest | `processed_waqfeya_books.log` is a directory. Delete it (`rm -rf processed_waqfeya_books.log`), then `touch processed_waqfeya_books.log` |
| Gradio: `Could not connect to the API` | The FastAPI service isn't up. Check `docker compose ps` and `docker compose logs app` |

---

## 🔐 Security

- Never commit real API keys. Use `.env` + `.env.example`.
- Rotate any key that has ever been shared in plaintext or committed by mistake.
- The snapshot contains only publicly available book text — see attribution below.

---

## 📜 License & Attribution

- **Code:** MIT License — see `LICENSE`
- **Books:** Sourced from [Waqfeya](https://waqfeya.net/) via the
  [`ieasybooks-org/waqfeya-library`](https://huggingface.co/datasets/ieasybooks-org/waqfeya-library) dataset.
  Please respect the original publishers' rights.
- **Qdrant snapshot:** Derived from the above dataset — provided for convenience.

---

## 🙏 Acknowledgements

- [DeepSeek](https://www.deepseek.com/) — LLM API
- [Qdrant](https://qdrant.tech/) — vector database
- [Ollama](https://ollama.com/) — local embedding runtime
- [LangChain](https://python.langchain.com/) — RAG orchestration
- [ieasybooks-org](https://huggingface.co/ieasybooks-org) — Waqfeya dataset
- [Gradio](https://www.gradio.app/) — chat UI
