import os
import gradio as gr
import requests
import json

# --- Configuration ---
# This must match the URL of your running FastAPI server
API_URL = os.getenv("API_URL", "http://127.0.0.1:8000/chat")

def call_api(message: str, history: list):
    
    full_response = ""
    
    try:
        # Send the POST request to the API
        response = requests.post(
            API_URL,
            json={"question": message},
            stream=True  # This is crucial for handling the stream
        )
        
        # Check for HTTP errors
        response.raise_for_status()

        # Iterate over the streaming response line by line
        for line in response.iter_lines():
            if line:
                try:
                    # Each line is a JSON object (bytes)
                    line_str = line.decode('utf-8')
                    data = json.loads(line_str)
                    
                    # Handle 'token' type
                    if data.get('type') == 'token':
                        full_response += data.get('data', '')
                        yield full_response
                    
                    # Handle 'sources' type
                    elif data.get('type') == 'sources':
                        full_response += data.get('data', '')
                        yield full_response
                    
                    # Handle 'error' type
                    elif data.get('type') == 'error':
                        full_response += f"\n\n**Error:** {data.get('data', 'Unknown error')}"
                        yield full_response
                
                except json.JSONDecodeError:
                    # Handle cases where a line is not valid JSON
                    print(f"Warning: Received non-JSON line: {line_str}")
                except Exception as e:
                    full_response += f"\n\n**Stream Processing Error:** {e}"
                    yield full_response

    except requests.exceptions.ConnectionError:
        yield "**Error:** Could not connect to the API. Is the FastAPI server (app_api.py) running?"
    except requests.exceptions.RequestException as e:
        yield f"**API Request Error:** {e}"
    except Exception as e:
        yield f"**An unexpected error occurred:** {e}"

# --- Create the Gradio Interface ---
theme = gr.themes.Default(
    font=[gr.themes.GoogleFont("Inter"), "system-ui", "sans-serif"]
)
iface = gr.ChatInterface(
    fn=call_api,
    theme = theme,
    title="📚 Islamic Textual Guidance (Waqfeya Library)",
    description="Ask a question in English about Islamic Jurisprudence and History. The answer will be streamed from a RAG API.",
    examples=[
                "What is the ruling on fasting for a traveler?",
                "Why did Prophet Muhammad (Peace be Upon Him) migrate to Madinah?",
                "When a man dies leaving his wife and children, who will take the ownership of his wealth?"
    ],
    cache_examples=False

)

if __name__ == "__main__":
    # By default, Gradio runs on port 7860
    iface.launch(server_name="0.0.0.0", server_port=7860)