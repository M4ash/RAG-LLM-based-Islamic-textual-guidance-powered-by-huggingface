import os
import sys
import dotenv
import argparse
from typing import List, Dict, Any
import uvicorn
import json
# --- FastAPI & Pydantic Imports ---
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from fastapi.responses import StreamingResponse

# New imports for Waqfeya ingestion
import ast
import io
import requests
import docx  # from python-docx
from datasets import load_dataset
from tqdm import tqdm  # For a helpful progress bar

# --- Refactored LCEL Imports ---
from langchain_core.runnables import RunnablePassthrough, RunnableLambda
from langchain_core.output_parsers import StrOutputParser
from operator import itemgetter

# LangChain and Qdrant imports
from langchain_core.prompts import PromptTemplate
from langchain_core.documents import Document
from langchain_community.vectorstores import Qdrant
from langchain_ollama import OllamaEmbeddings
# --- DEEPSEEK/OPENAI COMPATIBLE CHAT MODEL ---
from langchain_openai import ChatOpenAI
# --- Qdrant Imports ---
from qdrant_client import QdrantClient, models


# --- Configuration ---
# --- Configuration ---
def load_config() -> Dict[str, Any]:
    """Loads configuration from the .env file, including DeepSeek details."""
    dotenv.load_dotenv()
    
    config = {
        # --- Ollama/Embedding Config (Kept for Embeddings) ---
        "ollama_base_url": os.getenv("OLLAMA_BASE_URL"),
        "embedding_model": os.getenv("EMBEDDING_MODEL"),
        
        # --- DeepSeek Config (NEW) ---
        "deepseek_api_key": os.getenv("DEEPSEEK_API_KEY"),
        "deepseek_model_creative": os.getenv("DEEPSEEK_MODEL_CREATIVE"),
        "deepseek_model_factual": os.getenv("DEEPSEEK_MODEL_FACTUAL"),

        # --- Qdrant Database Config ---
        "qdrant_url": os.getenv("QDRANT_URL"),
        "collection_name": os.getenv("COLLECTION_NAME"),
        "processed_log_file": os.getenv("PROCESSED_BOOKS_LOG"),
    }
    
    # Check for missing QDRANT_URL
    if config["qdrant_url"] is None:
        print("Error: QDRANT_URL is not set in the .env file.")
        sys.exit(1)
        
    required_keys = [
        "deepseek_api_key", "deepseek_model_creative", "deepseek_model_factual", 
        "qdrant_url", "collection_name", "processed_log_file", 
        "ollama_base_url", "embedding_model"
    ]

    for key in required_keys:
        if config.get(key) is None:
            print(f"Error: {key.upper()} is not set in the .env file.")
            sys.exit(1)
            
    print("Configuration loaded successfully.")
    return config

# --- File Processing Log ---
def load_processed_files(log_file: str) -> List[str]:
    """Loads the list of already processed book IDs."""
    if not os.path.exists(log_file):
        return []
    with open(log_file, 'r', encoding='utf-8') as f:
        return [line.strip() for line in f]

def save_processed_file(log_file: str, file_path: str):
    """Saves a new book ID to the processed log."""
    with open(log_file, 'a', encoding='utf-8') as f:
        f.write(f"{file_path}\n")

# --- Waqfeya Ingestion Helpers ---
def clean_path(path_string: str) -> str | None:
    """Cleans the 'docx_paths' string from the dataset."""
    if not path_string:
        return None
    try:
        path_list = ast.literal_eval(path_string)
        if path_list and isinstance(path_list, list):
            return path_list[0]
    except (ValueError, SyntaxError):
        return path_string.strip("[]'\" ")
    return None

def get_paragraphs_from_docx_url(docx_url: str) -> List[str] | None:
    """Downloads and extracts text paragraphs from a .docx URL."""
    paragraphs = []
    try:
        response = requests.get(docx_url, timeout=30)
        response.raise_for_status()
        file_stream = io.BytesIO(response.content)
        document = docx.Document(file_stream)
        
        for para in document.paragraphs:
            text = para.text.strip()
            if text:
                paragraphs.append(text)
        return paragraphs
        
    except requests.exceptions.RequestException as e:
        tqdm.write(f"  [Error] Download failed: {e}")
    except Exception as e:
        tqdm.write(f"  [Error] Failed to parse DOCX (file might be corrupt): {e}")
    return None

# --- Main Data Ingestion Function ---
def ingest_waqfeya_books(vector_store: Qdrant, config: Dict[str, Any]):
    """
    Loads, filters, and ingests books from the Waqfeya library.
    """
    
    DATASET_NAME = "ieasybooks-org/waqfeya-library"
    DOCX_PATH_COLUMN = "docx_paths"
    LOG_FILE = config["processed_log_file"]

    CATEGORIES_TO_PROCESS = ["الفرائض" , "أصول الفقه وقواعده", "الفقه العام", "السياسة الشرعية", "الفقه الحنفي", "الفقه المالكي", "الفقه الشافعي", "الفقه الحنبلي", "الفتاوى", "التاريخ الإسلامي", "تاريخ مكة المكرمة", "تاريخ المدينة المنورة"]
    
    print("\n--- Starting Data Ingestion ---")
    
    processed_books = load_processed_files(LOG_FILE)
    print(f"Loaded {len(processed_books)} processed book records.")

    try:
        print("Loading Waqfeya 'index' dataset...")
        index_dataset = load_dataset(DATASET_NAME, name="index", split="index")
    except Exception as e:
        print(f"Fatal Error: Could not load dataset index. {e}")
        return

    print(f"Filtering for {len(CATEGORIES_TO_PROCESS)} categories...")
    filtered_dataset = index_dataset.filter(
        lambda book: book['category'] in CATEGORIES_TO_PROCESS
    )
    print(f"Found {len(filtered_dataset)} total books in selected categories.")

    books_to_add = []
    for book in tqdm(filtered_dataset, desc="Checking for new books"):
        dirty_path = book[DOCX_PATH_COLUMN]
        book_id_path = clean_path(dirty_path)
        
        if not book_id_path:
            continue
            
        if book_id_path in processed_books:
            continue
            
        books_to_add.append((book, book_id_path))

    if not books_to_add:
        print("No new books to process. Vector database is up to date.")
        return
        
    print(f"\nFound {len(books_to_add)} new books to ingest. Starting processing...")
    
    for book, book_id_path in tqdm(books_to_add, desc="Ingesting new books"):
        
        title = book['title']
        category = book['category']
        author = book['author'] 
        
        relative_path = book_id_path[2:] if book_id_path.startswith('./') else book_id_path
        full_file_url = f"https://huggingface.co/datasets/{DATASET_NAME}/resolve/main/{relative_path}"
        
        tqdm.write(f"\nProcessing: '{title}' (Category: {category})")
        
        paragraphs = get_paragraphs_from_docx_url(full_file_url)
        
        if paragraphs:
            documents_for_qdrant = []
            for i, para_text in enumerate(paragraphs):
                
                metadata = {
                    "source_title": title,
                    "author": author,
                    "category": category,
                    "source_file": full_file_url,
                    "paragraph_num": i + 1
                }
                documents_for_qdrant.append(
                    Document(page_content=para_text, metadata=metadata)
                )
            
            if documents_for_qdrant:
                tqdm.write(f"  Success: Adding {len(documents_for_qdrant)} paragraphs to Qdrant.")
                vector_store.add_documents(documents_for_qdrant)
                save_processed_file(LOG_FILE, book_id_path)
            else:
                tqdm.write(f"  Skipped: Document had no text content.")
        else:
            tqdm.write(f"  Failed: Could not extract text from '{title}'.")
            
    print("New book ingestion complete.")


# --- Vector Store ---
def get_vector_store(config: Dict[str, Any]) -> Qdrant:
    """Initializes the Qdrant vector store by connecting to the server."""
    
    embedding_function = OllamaEmbeddings(
        model=config["embedding_model"],
        base_url=config["ollama_base_url"]
    )
    
    collection_name = config["collection_name"]
    QDRANT_URL = config["qdrant_url"]
    
    print(f"Connecting to Qdrant server at {QDRANT_URL}...")

    try:
        client = QdrantClient(url=QDRANT_URL)
        collections = client.get_collections().collections
        collection_names = [col.name for col in collections]
    except Exception as e:
        print(f"\nFatal Error: Could not connect to Qdrant server at {QDRANT_URL}.")
        print("Please ensure Qdrant is running and QDRANT_URL in .env is correct.")
        print(f"Error details: {e}")
        sys.exit(1)

    print("Successfully connected to Qdrant server.")

    if collection_name in collection_names:
        print(f"Loading existing collection: {collection_name}")
        vector_store = Qdrant(
            client=client,
            collection_name=collection_name,
            embeddings=embedding_function
        )
    else:
        print(f"Creating new collection: {collection_name}")
        
        print("Running a test embedding to get vector size...")
        try:
            test_embedding = embedding_function.embed_query("test")
            vector_size = len(test_embedding)
            print(f"Detected vector size: {vector_size}")
        except Exception as e:
            print(f"\nFatal Error: Could not connect to Ollama to get embedding size.")
            print(f"Please ensure Ollama is running and you have pulled: {config['embedding_model']}")
            print(f"Error details: {e}")
            sys.exit(1)

        try:
            client.recreate_collection(
                collection_name=collection_name,
                vectors_config=models.VectorParams(
                    size=vector_size,
                    distance=models.Distance.COSINE
                )
            )
            print(f"Successfully created collection '{collection_name}' on the server.")
        except Exception as e:
            print(f"Error creating Qdrant collection: {e}")
            sys.exit(1)
        
        vector_store = Qdrant(
            client=client,
            collection_name=collection_name,
            embeddings=embedding_function
        )

    return vector_store

# --- Helper Function ---
def format_docs_with_metadata(docs: List[Document]) -> str:
    """Formats retrieved documents with their metadata for the LLM (using original Arabic)."""
    formatted_context = []
    for i, doc in enumerate(docs):
        meta = doc.metadata
        source_header = (
            f"--- Context Source {i+1} ---\n"
            f"Book: {meta.get('source_title', 'Unknown Title')}\n"
            f"Author: {meta.get('author', 'Unknown Author')}\n"
            f"Paragraph: {meta.get('paragraph_num', 'N/A')}\n"
        )
        formatted_context.append(f"{source_header}\n{doc.page_content}\n")
    return "\n".join(formatted_context)

def parse_search_queries(response: str) -> List[str]:
    """Parses a numbered list of queries from the LLM's string response."""
    queries = []
    for line in response.splitlines():
        # Clean up "1. ", "2. ", etc. and any stray whitespace
        if '.' in line:
            query = line.split('.', 1)[-1].strip()
            if query:
                queries.append(query)
    # Fallback in case it just returns one line
    if not queries and response:
        queries.append(response.strip())
    return queries

def flatten_and_dedupe_docs(
    docs_lists: List[List[tuple[Document, float]]]
) -> List[tuple[Document, float]]:
    """
    Combines multiple lists of (doc, score) tuples, de-duplicates,
    and returns a single list sorted by the *highest* score for each doc.
    """
    all_docs = {} # Use a dict to dedupe
    
    for doc_list in docs_lists:
        for doc, score in doc_list:
            # We use page_content as the unique key
            # In a real-world app, you might use a unique doc ID
            content_key = doc.page_content 
            
            if content_key not in all_docs:
                all_docs[content_key] = (doc, score)
            else:
                # We already have this doc, keep the one with the *higher* score
                if score > all_docs[content_key][1]:
                     all_docs[content_key] = (doc, score)
    
    # Return the de-duplicated docs, sorted by score (highest first)
    sorted_docs = sorted(all_docs.values(), key=lambda x: x[1], reverse=True)
    return sorted_docs

# --- The chat_bot function ---
def chat_bot(config: Dict[str, Any], vector_store: Qdrant) -> Any:
    """Initializes RAG with Multi-Query Generation and score-based filtering."""

    # Define the DeepSeek API Base URL for OpenAI compatibility
    DEEPSEEK_API_BASE = "https://api.deepseek.com/v1" 
    
    # --- LLM Definitions: Using ChatOpenAI for DeepSeek ---
    
    # 1. The "Creative Brainstormer" for generating queries
    llm_creative = ChatOpenAI( 
        openai_api_key=config["deepseek_api_key"], # <-- Passed as string
        openai_api_base=DEEPSEEK_API_BASE,
        model=config["deepseek_model_creative"],
        temperature=0.5  # <-- Higher temp for creative query generation
    )
    
    # 2. The "Factual Analyst" for answering the question
    llm_factual = ChatOpenAI( 
        openai_api_key=config["deepseek_api_key"], # <-- Passed as string
        openai_api_base=DEEPSEEK_API_BASE,
        model=config["deepseek_model_factual"],
        temperature=0.0  # <-- Zero temp for factual, deterministic answers
    )

    # --- Search Query Generator ---
    search_query_template = """
    <s>[INST]
    You are an expert Islamic legal (Fiqh) researcher and a master of classical Arabic terminology.
    Your task is to generate some distinct Arabic search queries based on the user's English question
    to find the most relevant documents in a classical Islamic library.

    Guidelines:
    - Generate a numbered list of 3 to 5 queries.
    - Include synonyms, related legal terms, and different phrasings.
    - Think about how the topic might be indexed in a book (e.g., "Ruling on X", "Chapter of X").

    ---
    Example 1:
    Question: What is the ruling on fasting for a traveler?
    [/INST]
    1. حكم الصيام للمسافر
    2. رخصة الإفطار في السفر
    3. الصوم في السفر
    4. أحكام المسافر في رمضان

    <s>[INST]
    Example 2:
    Question: When a man dies leaving his wife and children, who inherits?
    [/INST]
    1. ميراث الزوجة والأولاد
    2. أحكام الميراث
    3. من يرث الرجل
    4. نصيب الزوجة من الميراث

    <s>[INST]
    Now, generate the queries for this question.
    Question: {question}
    [/INST]
    """
    search_query_prompt = PromptTemplate.from_template(search_query_template)

    # The query generation chain now includes the parser
    query_generator = (
        search_query_prompt 
        | llm_creative 
        | StrOutputParser() 
        | RunnableLambda(parse_search_queries) # <-- This parses the string into a List[str]
    )

    # --- Retriever (Now runs one query at a time) ---
    # We'll use a simple k=3, as we are running 3-5 queries.
    retriever_with_scores = RunnableLambda(
        lambda query: vector_store.similarity_search_with_score(query, k=3)
    )

    # --- Step 3: Refined Final Answer Prompt (NEW PROMPT) ---
    answer_template = """
    You are a factual assistant who answers questions in English based *only* on the provided Arabic context.

    <context>
    {context}
    </context>

    <question>
    {question}
    </question>

    You must strictly adhere to the following instructions for answering question.
    <instructions>
    1. Relevance Check:
    - If the context is irrelevant, reply strictly with:  
        "I am sorry, I could not find relevant information on that topic in the available library."

    2. If relevant:  
    - Write a concise English paragraph summarizing the answer using only the retrieved Arabic context.  

    3. Quran or Hadith References:
    - If the context contains Quranic verses or Hadith:  
        - Provide the **original Arabic text**.  
        - Provide an accurate **English translation** immediately below it.

    4. Finally, summarize the key points from the context that support your answer.

    NOTE: DO NOT ANSWER OUTSIDE THE PROVIDED CONTEXT.
    </instructions>

    """
    answer_prompt = PromptTemplate.from_template(answer_template)

    # --- Step 4: The LCEL Chain (NEW MULTI-QUERY LOGIC) ---
    
    def filter_docs_by_score(docs_with_scores: List[tuple[Document, float]], threshold: float = 0.6) -> List[tuple[Document, float]]:
        """Filters the list of (doc, score) tuples to keep only those above the threshold."""
        return [(doc, score) for doc, score in docs_with_scores if score > threshold]

    setup_and_retrieval = RunnablePassthrough.assign(
        # 1. Generate the list of queries (e.g., ["query1", "query2"])
        arabic_queries=query_generator
    ).assign(
        # 2. Run retrieval for *each* query in that list.
        docs_lists=itemgetter("arabic_queries") | retriever_with_scores.map()
    ).assign(
        # 3. Flatten, dedupe, and sort the results
        docs_with_scores=lambda x: flatten_and_dedupe_docs(x["docs_lists"])
    ).assign(
        # 4. Filter the combined list by the 0.6 threshold
        filtered_docs_with_scores=lambda x: filter_docs_by_score(x["docs_with_scores"])
    ).assign(
        # 5. Create 'context_docs' from the filtered list
        context_docs=lambda x: [doc for doc, score in x["filtered_docs_with_scores"]]
    ).assign(
        # 6.  NOW 'context_docs' exists. Create 'formatted_context'
        formatted_context=lambda x: format_docs_with_metadata(x["context_docs"])
    )

    # Generates the final answer using the factual LLM
    answer_generation = (
        {
            "context": itemgetter("formatted_context"), 
            "question": itemgetter("question")         
        }
        | answer_prompt
        | llm_factual  # <-- Use the factual LLM
        | StrOutputParser()
    )

    # Final chain
    qa_chain = (
        setup_and_retrieval
        | RunnablePassthrough.assign(result=answer_generation)
        | RunnablePassthrough.assign(context=itemgetter("filtered_docs_with_scores"))
    )

    return qa_chain


# --- FastAPI Pydantic Models ---
class ChatRequest(BaseModel):
    question: str = Field(..., description="The user's question in English.")


# --- FastAPI App Initialization ---
app = FastAPI(
    title="📚 Islamic Textual Guidance API",
    description="API for asking questions about Islamic Jurisprudence and History (powered by Waqfeya Library, Llama, and Qdrant)",
    version="1.0.0"
)

# Global holder for the initialized RAG chain
api_globals = {
    "qa_chain": None
}

# --- API Streaming Logic ---
async def stream_rag_response(qa_chain: Any, message: str):
    """
    Async generator to wrap the qa_chain.astream() and format as JSON (ndjson).
    This streams tokens, and then finally the source info.
    """
    partial_message = ""
    source_data = []

    try:
        # Use .astream() to asynchronously stream chunks from the RAG chain
        async for chunk in qa_chain.astream({"question": message}):
            
            # Stream the main answer tokens
            if "result" in chunk:
                partial_message += chunk["result"]
                # Yield a JSON object for each token
                yield json.dumps({"type": "token", "data": chunk["result"]}) + "\n"

            # Capture the source data (which comes in one of the last chunks)
            if "context" in chunk:
                source_data = chunk.get("context", [])
        
        # --- Format Sources ---
        # Once streaming is done, format and send the sources as a single chunk
        source_string = ""
        if source_data:
            source_string = "\n\n---\n**<small>Retrieved Sources :</small>**\n"
            source_string += "<small>\n"
            for i, (doc, score) in enumerate(source_data):
                meta = doc.metadata
                source_string += (
                    f"**Source {i+1} :**\n"
                    f"- **Book:** {meta.get('source_title', 'Unknown Title')}\n"
                    f"- **Author:** {meta.get('author', 'Unknown Author')}\n"
                    f"- **Paragraph:** {meta.get('paragraph_num', 'N/A')}\n\n\n"
                )
            source_string += "</small>"
        # Add a message if no sources were found but the answer wasn't an apology
        elif not "i am sorry" in partial_message.lower():
            source_string = "\n\n---\n*No sources found with similarity > 0.6*"

        # Yield the final source information
        if source_string:
            yield json.dumps({"type": "sources", "data": source_string}) + "\n"

    except Exception as e:
        print(f"Error during RAG stream: {e}")
        error_message = json.dumps({"type": "error", "data": f"An error occurred: {e}"})
        yield error_message + "\n"


# --- FastAPI Endpoints ---
@app.post("/chat")
async def chat_endpoint(request: ChatRequest):
    """
    Receives a question and streams back the RAG response.
    The stream is in new-line delimited JSON (ndjson) format.
    
    Each line is a JSON object with 'type' and 'data'.
    - `{"type": "token", "data": "..."}`
    - `{"type": "sources", "data": "..."}`
    - `{"type": "error", "data": "..."}`
    """
    if not api_globals["qa_chain"]:
        raise HTTPException(status_code=503, detail="RAG Chain is not initialized. Server may be starting.")
        
    return StreamingResponse(
        stream_rag_response(api_globals["qa_chain"], request.question),
        media_type="application/x-ndjson"
    )

@app.get("/")
async def root():
    return {"message": "Islamic Textual Guidance API is running. Post to /chat to ask a question."}


# --- Main Application ---
def main():
    """Main function to run ingestion or the FastAPI server."""

    parser = argparse.ArgumentParser(description="Run the Waqfeya RAG Chatbot API")
    parser.add_argument(
        '--ingest',
        action='store_true',
        help='Force data ingestion and processing. Does not start the API server.'
    )
    parser.add_argument(
        '--host',
        type=str,
        default='127.0.0.1',
        help='Host for the API server (default: 127.0.0.1)'
    )
    parser.add_argument(
        '--port',
        type=int,
        default=8000,
        help='Port for the API server (default: 8000)'
    )
    args = parser.parse_args()

    # --- Load config and vector store ONCE ---
    print("--- Initializing Services (Config and Vector Store) ---")
    config = load_config()
    vector_store = get_vector_store(config)


    if args.ingest:
        # --- INGESTION MODE ---
        print("--- Ingest flag detected. Running ingestion process... ---")
        ingest_waqfeya_books(vector_store, config)
        print("--- Ingestion complete. ---")
    else:
        # --- API SERVER MODE ---
        print("--- Initializing RAG Chain ---")
        # Initialize and store the chain in the global dict
        api_globals["qa_chain"] = chat_bot(config, vector_store)
        
        print(f"--- Starting FastAPI Server at http://{args.host}:{args.port} ---")
        print("View API docs at http://{args.host}:{args.port}/docs")
        
        # Start the Uvicorn server
        uvicorn.run(
            app,
            host=args.host,
            port=args.port
        )
            
if __name__ == "__main__":
    main()