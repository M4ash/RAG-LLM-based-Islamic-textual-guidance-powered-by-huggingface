import os
import sys
import dotenv
from typing import List, Dict, Any

def load_config() -> Dict[str, Any]:
    """Loads configuration from the .env file."""
    dotenv.load_dotenv()
    
    config = {
        "ollama_base_url": os.getenv("OLLAMA_BASE_URL"),
        "model_name": os.getenv("MODEL_NAME"),
        "embedding_model": os.getenv("EMBEDDING_MODEL"),
        "qdrant_url": os.getenv("QDRANT_URL"),
        "collection_name": os.getenv("COLLECTION_NAME"),
        "processed_log_file": os.getenv("PROCESSED_BOOKS_LOG"),
        
        # --- API URLs (Can be set in .env or defaults are used) ---
        "query_generator_url": os.getenv("QUERY_GENERATOR_URL", "http://127.0.0.1:8001/generate-query"),
        "retriever_url": os.getenv("RETRIEVER_URL", "http://127.0.0.1:8002/retrieve"),
    }
    
    # Check for core components
    if config["qdrant_url"] is None:
        print("Error: QDRANT_URL is not set in the .env file.")
        sys.exit(1)
        
    if config["ollama_base_url"] is None:
        print("Error: OLLAMA_BASE_URL is not set in the .env file.")
        sys.exit(1)
        
    print("Configuration loaded successfully from .env")
    return config