import requests
import json

print("Testing Ollama connection...")

# Test 1: Check Ollama is running
try:
    response = requests.get("http://localhost:11434/api/tags", timeout=10)
    print(f"Ollama status: {response.status_code}")
    models = response.json().get("models", [])
    print("Available models:")
    for model in models:
        print(f"  - {model['name']}")
except Exception as e:
    print(f"Ollama not running: {e}")
    exit()

# Test 2: Try to use phi3:mini:latest with small parameters
print("\nTesting phi3:mini:latest model with small parameters...")
payload = {
    "model": "phi3:mini:latest",
    "messages": [
        {"role": "system", "content": "You are a helpful assistant."},
        {"role": "user", "content": "Who is the Prime Minister of India?"}
    ],
    "stream": False,
    "options": {
        "num_ctx": 2048,
        "num_predict": 512,
        "temperature": 0.7,
        "top_p": 0.9
    }
}

try:
    response = requests.post(
        "http://localhost:11434/api/chat",
        json=payload,
        timeout=60
    )
    print(f"Response status: {response.status_code}")
    if response.status_code == 200:
        result = response.json()
        print(f"AI Response: {result.get('message', {}).get('content', 'No content')}")
    else:
        print(f"Error: {response.text}")
except Exception as e:
    print(f"Error calling Ollama: {type(e).__name__}: {e}")
    import traceback
    print(f"Traceback: {traceback.format_exc()}")
