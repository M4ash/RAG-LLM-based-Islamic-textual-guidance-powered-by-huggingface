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

### 3. Download the Qdrant snapshot (~6 GB)

The pre-built vector database is hosted on Google Drive (If you do not want to start from scratch and process with the embeddings all over again):

> **[⬇️ Download the Qdrant Snapshot (6 GB)](https://drive.google.com/file/d/1eOqffumOp9o2lsQXCnbcIDOQI7bg2cJH/view?usp=drive_link)**

The file will be named something like `islamic_waqfeya-XXXXXXXX.snapshot`.
You will need to have my permission to download the file.


### 4. Start the stack

```bash
docker compose up --build
```

The first run will:
- Build the Python image
- Start Qdrant, Ollama, FastAPI, and Gradio
- Pull `bge-m3` (~1.2 GB) inside the Ollama container

This takes **5–15 minutes** the first time. Wait until you see Ollama finish pulling the model.

### 5. 🔁 Restart once (required on first launch only)

The `app` service can start before Ollama finishes loading the model. Restart to make sure the API connects cleanly:

```bash
docker compose restart
```

> *Why?* Docker's `depends_on` only waits for the container to exist — not for the model to be pulled. On subsequent runs, the model is already cached and this step is unnecessary.

### 6. Upload the snapshot into Qdrant

Open the Qdrant dashboard: **http://localhost:6333/dashboard**

1. Click **Collections** → **Upload Snapshot**
2. Select the `.snapshot` file you downloaded
3. **Confirm the collection is named exactly** `islamic_waqfeya` — this matters, the app looks it up by that name

Alternatively, from the CLI:

```bash
curl -X POST 'http://localhost:6333/collections/islamic_waqfeya/snapshots/upload' \
  -F 'snapshot=@/path/to/islamic_waqfeya.snapshot'
```

**Verify the upload succeeded:**

```bash
curl -s http://localhost:6333/collections/islamic_waqfeya | grep -o '"points_count":[0-9]*'
# Expect: "points_count":<large number>  (typically > 1,000,000)
```

If it shows `"points_count":0`, the snapshot either didn't load or was uploaded under a different collection name.

### 7. Open the apps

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
| `PROCESSED_BOOKS_LOG` | `processed_waqfeya_books.log` | Incremental ingestion log|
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

# 4. Restore the snapshot into Qdrant
curl -X POST 'http://localhost:6333/collections/islamic_waqfeya/snapshots/upload' \
  -F 'snapshot=@/path/to/islamic_waqfeya.snapshot'

# 5. Run the backend and UI in two terminals
python app_api.py --host 0.0.0.0 --port 8000
python gradio_api.py
```

---

## 📥 Extending the Library (Optional — Advanced)

The snapshot ships with a curated selection. To **add more books** from the HuggingFace [Waqfeya dataset](https://huggingface.co/datasets/ieasybooks-org/waqfeya-library):

```bash
# Inside the app container
docker compose exec app python ingest.py

# Or locally
python ingest.py
```

The script:
1. Loads the dataset index
2. Filters by category (`الفرائض`, `الفقه العام`, `التاريخ الإسلامي`, etc.)
3. Skips books already listed in `processed_waqfeya_books.log`
4. Downloads each `.docx`, splits it into paragraphs, and adds them to Qdrant

### ⏱️ Time & resource expectations

**Ingestion is heavy.** Do **not** expect to bootstrap from an empty collection this way.

| Setup | Books / hour | Full library |
|---|---|---|
| CPU (8 cores) | ~15–30 | **~5–10 days** |
| GPU (RTX 3090) | ~300–600 | ~8–15 h |
| Snapshot upload | — | ~10–30 min |

**Use the snapshot as your base.** Ingest only if you want to add new books and store the embeddings in vector database.

### ⚠️ Gotchas before you ingest

1. **Log file must exist first** — Docker will create a *directory* named `processed_waqfeya_books.log` if the host file is missing, silently breaking the script mid-book. Fix:
   ```bash
   touch processed_waqfeya_books.log
   ```
2. **Collection dimension must match** — if `islamic_waqfeya` was already created with a different embedding model, delete it in the Qdrant dashboard before running.
3. **Watch the first book** — if you see `IsADirectoryError` or dimension errors, revisit the two notes above.
4. **Duplicates on crash** — a run that fails mid-book will re-ingest that book on the next run. Paragraphs from the failed attempt will appear as duplicates until stable point IDs are added.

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
├── app_api.py              # FastAPI server + RAG chain
├── gradio_api.py           # Gradio chat UI
├── ingest.py               # Standalone ingestion script
├── config.py               # Shared config loader
├── vector_store_utils.py   # Shared Qdrant/embedding helpers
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
| Every answer is *"I am sorry, I could not find…"* | **Snapshot wasn't loaded, or collection name ≠ `islamic_waqfeya`**. Verify with the `points_count` command above |
| Dimension-mismatch errors on `/chat` | The snapshot was built for `bge-m3` (1024-dim). Don't change `EMBEDDING_MODEL` |
| Ollama embedding timeout | First run pulls ~1.2 GB. Ensure Docker has ≥ 4 GB RAM |
| Snapshot upload fails at 6 GB | Use the `curl` CLI instead of the browser UI |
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
