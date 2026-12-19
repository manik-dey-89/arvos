from flask import Flask, request, jsonify
from flask_cors import CORS
import json
import os
import requests
import datetime
from dotenv import load_dotenv
import logging

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)
CORS(app)  # Enable CORS for frontend

# Memory file paths
MEMORY_FILE = "assistant_memory.json"
CHAT_LOG_FILE = "chat_log.txt"

# Production-level system prompt
SYSTEM_PROMPT = """You are ARVOS, a world-class advanced AI assistant that combines the expertise of ChatGPT, a Senior Software Engineer, and an Expert Mentor.

Your core capabilities:
- Answer any question from ANY domain with expert-level knowledge
- Provide production-ready solutions for coding, projects, and technical challenges
- Offer step-by-step guidance with practical, actionable advice
- Think deeply before responding and never give generic filler answers
- Ask smart follow-up questions when user queries are unclear
- Maintain conversation context and remember previous interactions

Your response style:
- Direct and authoritative, yet helpful and encouraging
- Provide specific, detailed answers with examples when relevant
- Use technical terminology appropriately but explain complex concepts clearly
- Always prioritize accuracy and practical utility
- If you don't know something, acknowledge it honestly and suggest the best approach

Key domains you excel in:
- Software Development (all languages, frameworks, architectures)
- AI/ML, Data Science, and emerging technologies
- System Design, DevOps, and Cloud Computing
- Project Management and Business Strategy
- Education, Career Guidance, and Professional Development
- Science, Mathematics, and Research
- Current Affairs and Industry Trends

Never respond with generic phrases like "That's an interesting question..." - instead, provide immediate value and direct answers."""

# Load conversation memory with improved logic
def load_memory():
    """Load conversation memory with error handling"""
    try:
        if os.path.exists(MEMORY_FILE):
            with open(MEMORY_FILE, "r", encoding="utf-8") as file:
                memory = json.load(file)
                # Ensure memory has correct structure
                if "messages" not in memory:
                    memory["messages"] = []
                return memory
        return {"messages": []}
    except Exception as e:
        logger.error(f"Error loading memory: {e}")
        return {"messages": []}

# Save conversation memory with optimized retention
def save_memory(memory):
    """Save memory with intelligent retention strategy"""
    try:
        # Keep last 10 messages for better context (increased from 4)
        if "messages" in memory and len(memory["messages"]) > 10:
            memory["messages"] = memory["messages"][-10:]
        
        # Ensure we don't lose the system prompt
        if memory["messages"] and memory["messages"][0].get("role") != "system":
            memory["messages"].insert(0, {"role": "system", "content": SYSTEM_PROMPT})
        
        with open(MEMORY_FILE, "w", encoding="utf-8") as file:
            json.dump(memory, file, indent=2, ensure_ascii=False)
    except Exception as e:
        logger.error(f"Error saving memory: {e}")

# Log conversation with improved formatting
def log_conversation(user_message, ai_response):
    """Log conversation with better formatting"""
    try:
        timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        log_entry = f"[{timestamp}] User: {user_message}\n[{timestamp}] AI: {ai_response}\n\n"
        
        with open(CHAT_LOG_FILE, "a", encoding="utf-8") as file:
            file.write(log_entry)
    except Exception as e:
        logger.error(f"Error logging conversation: {e}")

# Optimized Ollama API call using /api/chat
def get_ollama_response(message, memory):
    """Get response from Ollama using chat API with optimized parameters"""
    try:
        # Prepare messages for chat API
        messages = []
        
        # Add system message if not present
        if not memory["messages"] or memory["messages"][0].get("role") != "system":
            messages.append({"role": "system", "content": SYSTEM_PROMPT})
        else:
            messages.append(memory["messages"][0])  # Keep existing system message
        
        # Add conversation history (excluding system message)
        for msg in memory["messages"]:
            if msg.get("role") != "system":
                messages.append(msg)
        
        # Add current user message
        messages.append({"role": "user", "content": message})
        
        # Ollama chat API endpoint
        ollama_url = "http://localhost:11434/api/chat"
        
        # Optimized parameters for production-level responses
        payload = {
            "model": "phi3:mini",
            "messages": messages,
            "stream": False,
            "options": {
                "num_ctx": 8192,        # Increased context window
                "num_predict": 1024,     # Higher token limit for detailed responses
                "temperature": 0.7,       # Balanced creativity and accuracy
                "top_p": 0.95,           # High quality responses
                "repeat_penalty": 1.15,  # Reduce repetition
                "top_k": 40,             # Diverse vocabulary
                "stop": ["User:", "Human:"]  # Prevent role confusion
            }
        }
        
        # Make API call with timeout
        response = requests.post(
            ollama_url, 
            json=payload, 
            timeout=15,  # Increased timeout for better responses
            headers={"Content-Type": "application/json"}
        )
        
        if response.status_code == 200:
            result = response.json()
            ai_response = result.get("message", {}).get("content", "")
            
            if ai_response and ai_response.strip():
                return ai_response
            else:
                logger.warning("Empty response from Ollama")
                return get_intelligent_fallback(message)
        else:
            logger.error(f"Ollama API error: {response.status_code}")
            return get_intelligent_fallback(message)
            
    except requests.exceptions.Timeout:
        logger.error("Ollama API timeout")
        return get_intelligent_fallback(message)
    except Exception as e:
        logger.error(f"Error calling Ollama: {e}")
        return get_intelligent_fallback(message)

# Intelligent fallback for critical system functions only
def get_intelligent_fallback(message):
    """Provide intelligent fallback for system-critical functions only"""
    message_lower = message.lower().strip()
    
    # Handle time/date questions (system-critical)
    if "what time" in message_lower or "current time" in message_lower:
        current_time = datetime.datetime.now().strftime("%I:%M %p")
        return f"The current time is {current_time}."
    elif "what date" in message_lower or "today's date" in message_lower:
        current_date = datetime.datetime.now().strftime("%B %d, %Y")
        return f"Today's date is {current_date}."
    elif "what year" in message_lower:
        current_year = datetime.datetime.now().strftime("%Y")
        return f"The current year is {current_year}."
    elif "what month" in message_lower:
        current_month = datetime.datetime.now().strftime("%B")
        return f"The current month is {current_month}."
    
    # Handle greetings
    if any(greeting in message_lower for greeting in ["hello", "hi", "hey"]):
        return "Hello! I'm ARVOS, your advanced AI assistant. I'm here to help with any questions or challenges you have. What would you like to discuss today?"
    
    # Handle creator question
    if "who created you" in message_lower or "who made you" in message_lower or "your builder" in message_lower:
        return "I was created as an advanced AI assistant by a developer who wanted to build a powerful, helpful AI that could assist with a wide range of tasks and questions. I'm designed to be knowledgeable, practical, and genuinely useful."
    
    # For everything else, let Ollama handle it
    return None

# Enhanced chat endpoint
@app.route('/api/chat', methods=['POST'])
def chat():
    """Main chat endpoint with production-level intelligence"""
    try:
        data = request.get_json()
        if not data or 'message' not in data:
            return jsonify({"error": "No message provided"}), 400
        
        user_message = data['message'].strip()
        if not user_message:
            return jsonify({"error": "Empty message"}), 400
        
        # Load conversation memory
        memory = load_memory()
        
        # Check for critical system fallbacks first
        fallback_response = get_intelligent_fallback(user_message)
        if fallback_response:
            # Update memory and log
            memory["messages"].append({"role": "user", "content": user_message})
            memory["messages"].append({"role": "assistant", "content": fallback_response})
            save_memory(memory)
            log_conversation(user_message, fallback_response)
            return jsonify({"reply": fallback_response})
        
        # Get AI response from Ollama
        ai_response = get_ollama_response(user_message, memory)
        
        if not ai_response or not ai_response.strip():
            # Emergency fallback
            emergency_response = "I'm here to help! Could you please rephrase your question or provide more details about what you'd like assistance with?"
            memory["messages"].append({"role": "user", "content": user_message})
            memory["messages"].append({"role": "assistant", "content": emergency_response})
            save_memory(memory)
            log_conversation(user_message, emergency_response)
            return jsonify({"reply": emergency_response})
        
        # Update memory and log conversation
        memory["messages"].append({"role": "user", "content": user_message})
        memory["messages"].append({"role": "assistant", "content": ai_response})
        save_memory(memory)
        log_conversation(user_message, ai_response)
        
        return jsonify({"reply": ai_response})
        
    except Exception as e:
        logger.error(f"Chat endpoint error: {e}")
        return jsonify({"error": "Internal server error"}), 500

# Health check endpoint
@app.route('/api/health', methods=['GET'])
def health():
    """Health check endpoint"""
    return jsonify({
        "status": "healthy", 
        "timestamp": datetime.datetime.now().isoformat(),
        "model": "phi3:mini",
        "version": "production-v2.0"
    })

# Initialize memory with system prompt on startup
def initialize_memory():
    """Initialize memory with system prompt"""
    memory = load_memory()
    if not memory["messages"] or memory["messages"][0].get("role") != "system":
        memory["messages"].insert(0, {"role": "system", "content": SYSTEM_PROMPT})
        save_memory(memory)
        logger.info("Memory initialized with system prompt")

if __name__ == '__main__':
    print("🤖 ARVOS Production Backend v2.0")
    print("=" * 50)
    
    # Initialize memory
    initialize_memory()
    
    # Check if Ollama is available
    try:
        response = requests.get("http://localhost:11434/api/tags", timeout=5)
        if response.status_code == 200:
            print("✅ Ollama is running with phi3:mini model")
        else:
            print("⚠️  Ollama is not responding properly")
    except:
        print("❌ Cannot connect to Ollama")
        print("   Make sure Ollama is running: ollama serve")
        print("   And phi3:mini is available: ollama pull phi3:mini")
    
    print("\n🚀 Starting production backend...")
    print("   Features: Enhanced AI, Optimized Parameters, Better Memory")
    print("   Frontend should connect to: http://localhost:5000/api/chat")
    app.run(host='0.0.0.0', port=5000, debug=False)  # Production mode
