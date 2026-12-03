#!/bin/bash

# Start Ollama in the background.
/bin/ollama serve &
# Record Process ID.
pid=$!

# Pause for Ollama to start.
sleep 5

echo "🔴 Retrieve Embedding model..."
# Model name from your .env file [cite: 472]
ollama pull bge-m3:latest
echo "🟢 Done!"

# Wait for Ollama process to finish.
wait $pid