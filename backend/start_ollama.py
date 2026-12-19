import subprocess
import sys
import time
import requests

def check_ollama_running():
    try:
        response = requests.get("http://localhost:11434/api/tags", timeout=5)
        return response.status_code == 200
    except:
        return False

def start_ollama():
    print("Starting Ollama...")
    try:
        # Try to start Ollama
        process = subprocess.Popen(["ollama", "serve"], 
                              stdout=subprocess.PIPE, 
                              stderr=subprocess.PIPE)
        
        # Wait a bit for Ollama to start
        time.sleep(5)
        
        if check_ollama_running():
            print("✅ Ollama started successfully!")
            return process
        else:
            print("❌ Failed to start Ollama")
            return None
            
    except FileNotFoundError:
        print("❌ Ollama not found. Please install Ollama first:")
        print("   Visit: https://ollama.ai/download")
        return None
    except Exception as e:
        print(f"❌ Error starting Ollama: {e}")
        return None

def check_phi3_mini_installed():
    try:
        response = requests.get("http://localhost:11434/api/tags", timeout=5)
        if response.status_code == 200:
            models = response.json().get("models", [])
            for model in models:
                if "phi3:mini" in model.get("name", "").lower():
                    return True
        return False
    except:
        return False

def install_phi3_mini():
    print("Installing phi3:mini model...")
    try:
        process = subprocess.Popen(["ollama", "pull", "phi3:mini"], 
                              stdout=subprocess.PIPE, 
                              stderr=subprocess.PIPE)
        
        for line in process.stdout:
            print(line.decode().strip())
            
        if process.wait() == 0:
            print("✅ phi3:mini model installed successfully!")
            return True
        else:
            print("❌ Failed to install phi3:mini")
            return False
            
    except Exception as e:
        print(f"❌ Error installing phi3:mini: {e}")
        return False

if __name__ == "__main__":
    print("🤖 ARVOS Ollama Setup")
    print("=" * 40)
    
    # Check if Ollama is running
    if not check_ollama_running():
        print("Ollama is not running. Starting it...")
        ollama_process = start_ollama()
        if not ollama_process:
            sys.exit(1)
    else:
        print("✅ Ollama is already running!")
    
    # Check if phi3:mini is installed
    if not check_phi3_mini_installed():
        print("phi3:mini model not found. Installing...")
        if not install_phi3_mini():
            sys.exit(1)
    else:
        print("✅ phi3:mini model is already installed!")
    
    print("\n🚀 Setup complete! You can now run the backend:")
    print("   python main.py")
