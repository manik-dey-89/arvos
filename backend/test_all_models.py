import requests
import json

print("Testing all available Ollama models...")

# Get available models
try:
    response = requests.get("http://localhost:11434/api/tags", timeout=10)
    models = response.json().get("models", [])
    print(f"Found {len(models)} models:")
    for model in models:
        print(f"  - {model['name']} (size: {model['size'] / (1024**3):.1f} GB)")
except Exception as e:
    print(f"Error getting models: {e}")
    exit()

print("\n" + "="*60)

# Test each model
for model_info in models:
    model_name = model_info["name"]
    print(f"\nTesting model: {model_name}")
    print("-"*40)
    
    payload = {
        "model": model_name,
        "messages": [
            {"role": "system", "content": "You are a helpful assistant. Keep answers short."},
            {"role": "user", "content": "What is 2 + 2?"}
        ],
        "stream": False,
        "options": {
            "num_ctx": 1024,
            "num_predict": 64,
            "temperature": 0.1
        }
    }
    
    try:
        response = requests.post(
            "http://localhost:11434/api/chat",
            json=payload,
            timeout=30
        )
        if response.status_code == 200:
            result = response.json()
            ai_response = result.get("message", {}).get("content", "No content")
            print(f"SUCCESS! Response: {ai_response.strip()}")
        else:
            print(f"ERROR: Status {response.status_code} - {response.text}")
    except requests.exceptions.Timeout:
        print("TIMEOUT: Model took too long to respond")
    except Exception as e:
        print(f"ERROR: {type(e).__name__}: {e}")
        import traceback
        print(f"Traceback: {traceback.format_exc()}")
