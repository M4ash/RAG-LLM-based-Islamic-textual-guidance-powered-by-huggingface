import os
import sys
from typing import Dict, Any

# LangChain and Qdrant imports
from langchain_community.vectorstores import Qdrant
from langchain_ollama import OllamaEmbeddings
from qdrant_client import QdrantClient, models

def get_vector_store(config: Dict[str, Any]) -> Qdrant:
    """
    Initializes the Qdrant vector store by connecting to the server.
    If the collection doesn't exist, it creates it.
    """
    
    # --- 1. Get Embedding Function ---
    if not config.get("embedding_model"):
        print("Error: EMBEDDING_MODEL not configured in .env. Cannot create vector store.")
        sys.exit(1)
        
    try:
        embedding_function = OllamaEmbeddings(
            model=config["embedding_model"],
            base_url=config["ollama_base_url"]
        )
    except Exception as e:
        print(f"\nFatal Error: Could not connect to Ollama at {config['ollama_base_url']}.")
        print(f"Please ensure Ollama is running and accessible.")
        print(f"Error details: {e}")
        sys.exit(1)

    
    collection_name = config["collection_name"]
    QDRANT_URL = config["qdrant_url"]
    
    if not collection_name:
        print("Error: COLLECTION_NAME not configured in .env.")
        sys.exit(1)
        
    print(f"Connecting to Qdrant server at {QDRANT_URL}...")

    # --- 2. Connect to Qdrant Client ---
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

    # --- 3. Check/Create Collection ---
    if collection_name in collection_names:
        print(f"Loading existing collection: {collection_name}")
    else:
        print(f"Collection '{collection_name}' not found. Creating new collection...")
        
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
    
    # --- 4. Initialize and return Qdrant store object ---
    vector_store = Qdrant(
        client=client,
        collection_name=collection_name,
        embeddings=embedding_function
    )
    
    return vector_store