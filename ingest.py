import os
import sys
import argparse
from typing import List, Dict, Any
import ast
import io
import requests
import docx  # from python-docx
from datasets import load_dataset
from tqdm import tqdm  # For a helpful progress bar

from langchain_core.documents import Document
from langchain_community.vectorstores import Qdrant

# --- NEW SHARED IMPORTS ---
from config import load_config
from vector_store_utils import get_vector_store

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
    
    if not config.get("processed_log_file"):
        print("Error: PROCESSED_BOOKS_LOG not set in .env")
        sys.exit(1)
        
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


# --- Main Application (Ingestion) ---
def main():
    """Main function to run the ingestion process."""
    
    parser = argparse.ArgumentParser(description="Run the Waqfeya Ingestion Service")
    args = parser.parse_args()

    # Use the imported functions
    config = load_config()
    vector_store = get_vector_store(config)

    print("Running ingestion process...")
    ingest_waqfeya_books(vector_store, config)
            
if __name__ == "__main__":
    main()