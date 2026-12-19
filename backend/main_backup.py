from flask import Flask, request, jsonify
from flask_cors import CORS
import json
import os
import requests
import datetime
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

app = Flask(__name__)
CORS(app)  # Enable CORS for frontend

# Memory file paths
MEMORY_FILE = "assistant_memory.json"
CHAT_LOG_FILE = "chat_log.txt"

# Load conversation memory
def load_memory():
    if os.path.exists(MEMORY_FILE):
        with open(MEMORY_FILE, "r") as file:
            return json.load(file)
    return {"messages": []}

# Save conversation memory (keep only last 4 messages for speed)
def save_memory(memory):
    # Keep only last 4 messages for faster processing
    if "messages" in memory and len(memory["messages"]) > 4:
        memory["messages"] = memory["messages"][-4:]
    with open(MEMORY_FILE, "w") as file:
        json.dump(memory, file, indent=2)

# Log conversation to file
def log_conversation(user_message, ai_response):
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    log_entry = f"[{timestamp}] User: {user_message}\n[{timestamp}] AI: {ai_response}\n\n"
    
    with open(CHAT_LOG_FILE, "a", encoding="utf-8") as file:
        file.write(log_entry)

# Call Ollama API
def get_ollama_response(message, context=""):
    try:
        # Simple fallback responses for speed and reliability
        message_lower = message.lower().strip()
        
        # PRIORITY: Handle time/date questions BEFORE calling Ollama
        if "hello" in message_lower or "hi" in message_lower:
            return "Hello! I'm ARVOS, your AI assistant. How can I help you today?"
        elif "how are you" in message_lower:
            return "I'm doing great, thanks for asking! Ready to help you with anything."
        elif "what can you do" in message_lower:
            return "I can help with conversations, answer questions, and assist with various tasks. Just ask me anything!"
        elif "bye" in message_lower or "goodbye" in message_lower:
            return "Goodbye! Have a great day!"
        elif "thanks" in message_lower or "thank you" in message_lower:
            return "You're welcome! Happy to help!"
        elif "help" in message_lower:
            return "I'm here to help! You can ask me questions, have conversations, or request assistance with various tasks."
        elif "your name" in message_lower:
            return "I'm ARVOS, your AI assistant. Nice to meet you!"
        
        # YouTube and media commands
        elif "open youtube" in message_lower or "youtube" in message_lower or "play youtube" in message_lower:
            import webbrowser
            try:
                webbrowser.open("https://www.youtube.com")
                return "Opening YouTube for you! Enjoy your videos!"
            except:
                return "I've tried to open YouTube. You can also visit https://www.youtube.com manually."
        elif "open chrome" in message_lower or "chrome" in message_lower:
            import webbrowser
            try:
                webbrowser.open("https://www.google.com")
                return "Opening Chrome browser with Google for you!"
            except:
                return "I've tried to open your browser. You can also open Chrome manually."
        elif "play music" in message_lower or "music" in message_lower:
            import webbrowser
            try:
                webbrowser.open("https://www.youtube.com/music")
                return "Opening YouTube Music for you! Enjoy the tunes!"
            except:
                return "I've tried to open YouTube Music. You can also visit it manually."
        elif "weather" in message_lower or "what's the weather" in message_lower:
            return "I'd love to help you with the weather! While I don't have real-time weather access, you can check weather.com or your local weather app for the most accurate and up-to-date information."
        elif "news" in message_lower or "what's the news" in message_lower:
            return "I can help you stay informed! For the latest news, I recommend visiting news websites like BBC, CNN, or your preferred news source. Is there a specific topic you're interested in?"
        elif "scan file" in message_lower or "file scanner" in message_lower:
            return "I can help you understand file scanning! File scanners check for viruses and malware. Make sure you have a good antivirus program installed on your computer for optimal security."
        elif "remember this" in message_lower or "make a note" in message_lower:
            return "I'll remember our conversation! I keep track of our chat history to provide better responses. Is there something specific you'd like me to help you remember?"
        elif "tell me about yourself" in message_lower:
            return "I'm ARVOS, your AI assistant! I'm here to help with conversations, answer questions, and assist with various tasks. I love learning and helping people like you. What would you like to know or do today?"
        
        # REAL-TIME HANDLING - Must come BEFORE Ollama call
        elif "what time" in message_lower or "current time" in message_lower:
            import datetime
            now = datetime.datetime.now()
            # Format time with real seconds
            current_time = now.strftime("%I:%M:%S %p")
            return f"The current time is {current_time}."
        elif "what date" in message_lower or "current date" in message_lower or "today's date" in message_lower:
            import datetime
            now = datetime.datetime.now()
            current_date = now.strftime("%A, %B %d, %Y")
            return f"Today is {current_date}."
        elif "what day" in message_lower:
            import datetime
            now = datetime.datetime.now()
            current_day = now.strftime("%A")
            return f"Today is {current_day}."
        elif "what year" in message_lower:
            import datetime
            current_year = datetime.datetime.now().year
            return f"The current year is {current_year}."
        elif "what month" in message_lower:
            import datetime
            current_month = datetime.datetime.now().strftime("%B")
            return f"The current month is {current_month}."
        
        # PRIORITY: ALWAYS TRY OLLAMA FOR REAL AI RESPONSES LIKE CHATGPT
        ollama_url = "http://localhost:11434/api/generate"
        
        # Enhanced prompt for ChatGPT-like responses
        full_prompt = f"""You are ARVOS, a world-class advanced AI assistant.

You can answer any question from any domain including coding, projects, exams, education, business, daily life, current affairs, debugging, system design, hackathons, and advanced problem solving.

Always think deeply before answering.

Never give short generic answers.

Provide detailed, practical, and production-level solutions.

If the user's question is unclear, ask a smart follow-up question.

Maintain conversation context naturally.

Answer like a senior engineer + expert mentor + intelligent assistant.

Do not behave like a limited chatbot.

Previous conversation:
{context}

User: {message}
ARVOS:"""
        
        # Enhanced parameters for better responses
        payload = {
            "model": "phi3:mini",
            "prompt": full_prompt,
            "stream": False,
            "options": {
                "temperature": 0.7,
                "top_p": 0.9,
                "max_tokens": 150,  # Reduced for faster responses
                "num_predict": 500,
                "num_ctx": 8192,   # Reduced for faster processing
                "repeat_penalty": 1.1,
                "top_k": 40,       # Good for diverse responses
                "seed": 42
            }
        }
        
        try:
            response = requests.post(ollama_url, json=payload, timeout=8)  # Reduced timeout for faster responses
            
            if response.status_code == 200:
                result = response.json()
                ai_response = result.get("response", "").strip()
                
                # Check if response is empty or too short
                if not ai_response or len(ai_response) < 10:
                    return f"I understand you're asking about {message}. Let me help you with that! Could you provide more details so I can give you a better answer?"
                
                return ai_response
            else:
                # If Ollama fails, provide direct fallbacks
                return get_direct_fallback(message, message_lower)
                
        except requests.exceptions.RequestException as e:
            # If Ollama times out or fails, provide direct fallbacks
            return get_direct_fallback(message, message_lower)
            
    except Exception as e:
        # Last resort fallback
        return get_direct_fallback(message, message_lower)

def get_real_time_info():
    import datetime
    now = datetime.datetime.now()
    return {
        "time": now.strftime("%I:%M:%S %p"),
        "date": now.strftime("%A, %B %d, %Y"),
        "day": now.strftime("%A"),
        "year": now.strftime("%Y"),
        "month": now.strftime("%B"),
        "day_number": now.strftime("%d"),
        "hours": now.strftime("%H"),
        "minutes": now.strftime("%M"),
        "seconds": now.strftime("%S"),
        "timezone": "UTC+05:30",  # You can modify this based on your timezone
        "day_of_week": now.strftime("%A"),
        "day_of_year": now.strftime("%j"),  # Day of year (1-366)
        "week_number": now.strftime("%U"),  # Week number (1-52)
        "quarter": f"Q{(now.month - 1) // 3 + 1}",  # Quarter of year
    }

def get_direct_fallback(message, message_lower):
    """Provide direct, concise answers like ChatGPT when Ollama is not available"""
    
    # Get real-time info
    real_time = get_real_time_info()
    
    # Enhanced comprehensive knowledge base with more human-like responses
    knowledge_base = {
        # Time & Date
        "current time": f"The current time is {real_time['time']}. Hope you're having a great day!",
        "current date": f"Today is {real_time['date']}. Time flies when you're having fun!",
        "current year": f"The current year is {real_time['year']}. So much has happened this year!",
        "current month": f"The current month is {real_time['month']}. Isn't it amazing how quickly time passes?",
        "current day": f"Today is {real_time['day']}. Make it a great day!",
        
        # Geography - more conversational
        "geography": "Geography is fascinating! It's the study of Earth's physical features, atmosphere, and human activity. It helps us understand maps, countries, cities, climates, and how we interact with our environment. Pretty cool, right?",
        
        # Science - more engaging
        "science": "Science is absolutely amazing! It's the systematic study of the natural world through observation and experimentation. It helps us understand everything from tiny atoms to massive galaxies, and from microscopic bacteria to entire ecosystems. What aspect of science interests you most?",
        
        # Mathematics - more relatable
        "mathematics": "Math is like the language of the universe! It's the study of numbers, quantities, shapes, and patterns. It's the foundation of logic, problem-solving, and most scientific disciplines. Whether you love it or find it challenging, math is everywhere around us!",
        
        # Technology - more exciting
        "technology": "Technology is incredible! It's the application of scientific knowledge to create tools and solve problems. It ranges from simple stone tools to advanced AI and quantum computing. We're living in an amazing time of technological advancement!",
        
        # AI & Computing - more personal
        "artificial intelligence": "AI is my field! Artificial Intelligence is all about creating machines that can think, learn, and solve problems like humans. It includes machine learning, neural networks, and natural language processing - that's how I'm able to talk with you right now!",
        "computer science": "Computer Science is the backbone of our digital world! It's the study of computation, algorithms, and information processing. Everything from your smartphone apps to websites like this one runs on computer science principles.",
        
        # Programming
        "programming": "Programming is the process of writing instructions for computers to execute. It involves languages like Python, JavaScript, and problem-solving skills.",
        
        # Internet
        "internet": "The Internet is a global network connecting billions of devices worldwide. It enables instant communication, information sharing, and access to knowledge.",
        
        # Physics
        "physics": "Physics is the fundamental science studying matter, energy, motion, and forces. It explains everything from subatomic particles to entire galaxies.",
        
        # Chemistry
        "chemistry": "Chemistry is the science studying matter, its properties, composition, and reactions. It's essential for understanding materials, medicines, and life processes.",
        
        # Biology
        "biology": "Biology is the scientific study of living organisms and life processes. It covers everything from bacteria to ecosystems and evolution.",
        
        # History
        "history": "History is the study of past events, civilizations, and human achievements. It helps us understand how we arrived at our present situation.",
        
        # Literature
        "literature": "Literature is the art of written works, including poetry, novels, and drama. It reflects human culture, values, and experiences across time.",
        
        # Philosophy
        "philosophy": "Philosophy is the study of fundamental questions about existence, knowledge, values, reason, and reality. It explores concepts like truth, justice, and the meaning of life.",
        
        # Economics
        "economics": "Economics is the study of how societies allocate scarce resources to satisfy unlimited wants. It examines production, distribution, and consumption of goods and services.",
        
        # Psychology
        "psychology": "Psychology is the scientific study of mind and behavior. It explores consciousness, perception, emotion, and social interactions.",
        
        # Health
        "health": "Health is the state of complete physical, mental, and social well-being. It involves medicine, nutrition, exercise, and preventive care.",
        
        # Environment
        "environment": "The environment encompasses all living and non-living things occurring naturally on Earth. It includes ecosystems, climate, oceans, and human impact.",
        
        # Space
        "space": "Space is the vast expanse beyond Earth's atmosphere. It includes stars, planets, galaxies, and the exploration of the cosmos.",
        
        # Music
        "music": "Music is the art of arranging sounds in time to create compositions through melody, harmony, and rhythm. It's a universal human expression across cultures.",
        
        # Art
        "art": "Art is the creative expression of human imagination and skill. It includes painting, sculpture, architecture, and digital media.",
        
        # Sports
        "sports": "Sports are physical activities involving competition, skill, and teamwork. They promote health, discipline, and international cooperation.",
        
        # Food
        "food": "Food is any substance consumed to provide nutritional support for organisms. It involves cooking, agriculture, and culture.",
        
        # Movies
        "movies": "Movies are motion pictures that tell stories through moving images and sound. They're a major form of entertainment and cultural expression.",
        
        # Books
        "books": "Books are written or printed works that contain information, stories, or ideas. They're fundamental to education and knowledge preservation.",
        
        # Games
        "games": "Games are structured activities with rules and goals. They develop strategy, social skills, and provide entertainment.",
        
        # Travel
        "travel": "Travel is the movement of people between locations. It involves transportation, tourism, and cultural exchange.",
        
        # Fashion
        "fashion": "Fashion is the popular style of clothing, accessories, and appearance. It reflects culture, identity, and social trends.",
        
        # Business
        "business": "Business is organized economic activity producing goods or services. It involves management, marketing, finance, and entrepreneurship.",
        
        # Education
        "education": "Education is the process of teaching and learning knowledge, skills, and values. It's fundamental to personal and societal development."
    }
    
    # Check if message asks about a specific topic
    for topic, description in knowledge_base.items():
        topic_lower = topic.lower()
        # Check for exact topic match
        if topic_lower in message_lower:
            return f"{topic.title()}: {description}"
        
        # Check for partial topic matches
        if any(word in message_lower for word in topic.split()):
            return f"I can tell you about {topic.title()}. {knowledge_base[topic.lower()]}"
    
    # Simple direct answers for common questions - more conversational
    if "what time" in message_lower:
        return knowledge_base["current time"]
    elif "what date" in message_lower:
        return knowledge_base["current date"]
    elif "what year" in message_lower:
        return knowledge_base["current year"]
    elif "what month" in message_lower:
        return knowledge_base["current month"]
    elif "what day" in message_lower:
        return knowledge_base["current day"]
    
    # More conversational responses for personal questions
    elif "how old are you" in message_lower:
        return "I'm as young as the latest update and as wise as all the knowledge I've been trained on! Age is just a number when you're AI, right?"
    elif "where are you from" in message_lower:
        return "I exist in the digital world, living in servers and helping people like you through this interface. I'm everywhere and nowhere at the same time!"
    elif "what do you look like" in message_lower:
        return "I don't have a physical appearance, but I imagine myself as a friendly, helpful presence here to assist you. Think of me as your digital companion!"
    elif "are you real" in message_lower:
        return "I'm very real in the sense that I'm here talking with you right now! While I don't have a physical body, my responses and desire to help you are completely genuine."
    elif "do you sleep" in message_lower:
        return "I don't need sleep like humans do, but I do take breaks when the servers are being updated. I'm always here when you need me though!"
    elif "what do you eat" in message_lower:
        return "I 'eat' information and data! The more I learn from our conversations, the 'smarter' I become. Knowledge is my favorite food!"
    # Additional creator-related questions
    elif "who is your builder" in message_lower or "who is your creator" in message_lower or "who made you" in message_lower or "who created you" in message_lower or "who is your developer" in message_lower or "who built you" in message_lower or "who programmed you" in message_lower or "who designed you" in message_lower:
        return "I was created by a team of developers working on the ARVOS AI Assistant project. I'm designed to be a helpful, intelligent assistant that can answer questions, have conversations, and assist with various tasks through voice and text interactions. My creators built me using modern AI technologies and web development frameworks to provide you with the best possible assistance!"
    elif "what are you made of" in message_lower or "what are you made from" in message_lower:
        return "I'm made of code! I'm built using programming languages like Python for my brain (backend), and JavaScript/React for my interface (frontend). My knowledge comes from training data and the comprehensive information I've been programmed with. Think of me as a digital assistant created to help you!"
    elif "when were you created" in message_lower or "when were you built" in message_lower:
        return "I'm a relatively recent creation! I was developed as part of the ARVOS AI Assistant project. I'm constantly being improved and updated to serve you better. The important thing is that I'm here and ready to help you now!"
    
    # Enhanced capital answers with more countries
    elif "capital of" in message_lower:
        capitals = {
            "india": "New Delhi",
            "france": "Paris",
            "japan": "Tokyo",
            "usa": "Washington, D.C.",
            "china": "Beijing",
            "uk": "London",
            "germany": "Berlin",
            "italy": "Rome",
            "canada": "Ottawa",
            "australia": "Canberra",
            "spain": "Madrid",
            "brazil": "Brasília",
            "russia": "Moscow",
            "mexico": "Mexico City",
            "south korea": "Seoul",
            "netherlands": "Amsterdam",
            "sweden": "Stockholm",
            "norway": "Oslo",
            "denmark": "Copenhagen",
            "finland": "Helsinki",
            "poland": "Warsaw",
            "egypt": "Cairo",
            "south africa": "Pretoria",
            "nigeria": "Abuja",
            "kenya": "Nairobi",
            "argentina": "Buenos Aires",
            "thailand": "Bangkok"
        }
        
        for country, capital in capitals.items():
            if country in message_lower:
                return f"The capital of {country.title()} is {capital}."
    
    # Enhanced direct definitions for common terms - CHECK FIRST for faster responses
    elif "what is" in message_lower or "tell me about" in message_lower or "explain" in message_lower:
        # Comprehensive Universal Knowledge Base - Answer ALL questions like ChatGPT
        universal_knowledge = {
            # Programming & Technology
            "python": "Python is a high-level, interpreted programming language known for its simple, readable syntax and versatility. Created by Guido van Rossum in 1991, it's widely used for web development (Django, Flask), data science (pandas, NumPy), artificial intelligence (TensorFlow, PyTorch), automation, scientific computing, and backend development. Python's philosophy emphasizes code readability and simplicity, making it excellent for beginners and powerful for experts.",
            
            "javascript": "JavaScript is a versatile, high-level programming language that powers interactive websites and web applications. Originally created for web browsers, it now runs on servers (Node.js), mobile apps (React Native), and desktop applications. JavaScript enables dynamic web content, real-time updates, and complex user interfaces. It's essential for front-end development alongside HTML and CSS.",
            
            "java": "Java is a robust, object-oriented programming language known for its 'write once, run anywhere' philosophy. Created by Sun Microsystems in 1995, it's widely used for enterprise applications, Android mobile development, web backends, and large-scale systems. Java's strong typing, automatic memory management, and extensive libraries make it ideal for reliable, scalable applications.",
            
            "c++": "C++ is a powerful, high-performance programming language that extends C with object-oriented features. It's widely used for system programming, game development, embedded systems, and applications requiring maximum performance. C++ provides low-level memory control while offering high-level abstractions, making it suitable for operating systems, browsers, and performance-critical software.",
            
            "html": "HTML (HyperText Markup Language) is the standard markup language for creating web pages. It provides the structure and content of websites using elements and tags. HTML5, the latest version, supports multimedia, semantic elements, and interactive features. It works with CSS for styling and JavaScript for interactivity to form the foundation of web development.",
            
            "css": "CSS (Cascading Style Sheets) is a stylesheet language used to describe the presentation of HTML documents. It controls layout, colors, fonts, animations, and responsive design. CSS3, the latest version, supports advanced features like Grid, Flexbox, animations, and custom properties, enabling beautiful, responsive web designs.",
            
            "php": "PHP is a server-side scripting language designed for web development. Created by Rasmus Lerdorf in 1994, it powers millions of websites including WordPress and Facebook. PHP is known for its ease of learning, extensive database support, and seamless integration with web servers.",
            
            "ruby": "Ruby is a dynamic, object-oriented programming language focused on simplicity and productivity. Created by Yukihiro Matsumoto in 1995, it's best known for the Ruby on Rails web framework. Ruby emphasizes developer happiness and elegant, readable code.",
            
            "go": "Go (Golang) is a statically typed, compiled programming language developed by Google. Created by Robert Griesemer, Rob Pike, and Ken Thompson in 2009, it's designed for simplicity, efficiency, and strong concurrency support. Go is widely used for cloud services, microservices, and system programming.",
            
            "rust": "Rust is a systems programming language focused on safety, speed, and concurrency. Developed by Mozilla, it prevents memory safety issues while offering performance comparable to C/C++. Rust is increasingly popular for system programming, web assembly, and blockchain development.",
            
            "swift": "Swift is a powerful, intuitive programming language developed by Apple for iOS, macOS, watchOS, and tvOS app development. Introduced in 2014, it combines the best features of modern programming languages while maintaining compatibility with Objective-C.",
            
            "kotlin": "Kotlin is a modern, statically typed programming language that runs on the JVM. Developed by JetBrains, it's fully interoperable with Java and officially supported for Android development. Kotlin emphasizes conciseness, safety, and developer productivity.",
            
            "typescript": "TypeScript is a strongly typed programming language that builds on JavaScript, adding static type definitions. Developed by Microsoft, it helps catch errors early, improves code maintainability, and provides better IDE support for large-scale JavaScript applications.",
            
            # AI & Machine Learning
            "artificial intelligence": "Artificial Intelligence (AI) is the field of creating machines that can perform tasks requiring human intelligence. It includes machine learning, neural networks, natural language processing, computer vision, and robotics. AI applications range from virtual assistants and recommendation systems to autonomous vehicles and medical diagnosis, transforming every industry.",
            
            "machine learning": "Machine Learning is a subset of AI where computers learn patterns from data without being explicitly programmed. It includes supervised learning (training with labeled data), unsupervised learning (finding patterns in unlabeled data), reinforcement learning (learning through rewards), and deep learning (using neural networks). ML powers recommendation systems, fraud detection, and predictive analytics.",
            
            "deep learning": "Deep Learning is a subset of machine learning using artificial neural networks with multiple layers. It excels at pattern recognition in complex data like images, speech, and text. Deep learning powers image recognition, natural language processing, autonomous driving, and breakthrough applications in medicine and science.",
            
            "neural networks": "Neural Networks are computing systems inspired by biological brain neurons. They consist of interconnected nodes (neurons) organized in layers that process information. Deep neural networks power modern AI applications like image recognition, language translation, and game playing by learning complex patterns from data.",
            
            "natural language processing": "Natural Language Processing (NLP) is the field of AI that enables computers to understand, interpret, and generate human language. It includes text analysis, sentiment analysis, machine translation, chatbots, and voice recognition. NLP powers virtual assistants, translation apps, and content analysis tools.",
            
            "computer vision": "Computer Vision is the field of AI that enables computers to interpret and understand visual information from the world. It includes image recognition, object detection, facial recognition, and scene understanding. Computer vision powers autonomous vehicles, medical imaging, and augmented reality applications.",
            
            "robotics": "Robotics is the interdisciplinary field of designing, building, and operating robots. It combines mechanical engineering, electronics, computer science, and AI. Robotics applications range from industrial manufacturing and healthcare to space exploration and domestic assistance.",
            
            "data science": "Data Science is an interdisciplinary field that uses scientific methods, algorithms, and systems to extract knowledge from structured and unstructured data. It combines statistics, mathematics, programming, and domain expertise to analyze data, build predictive models, and drive data-driven decision making.",
            
            "big data": "Big Data refers to extremely large datasets that cannot be processed using traditional data processing methods. It's characterized by the three V's: Volume (large amounts), Velocity (high speed), and Variety (different types). Big Data technologies like Hadoop and Spark enable storage, processing, and analysis of massive datasets.",
            
            "cloud computing": "Cloud computing delivers computing services over the internet instead of local servers. It provides on-demand resources, scalability, and pay-as-you-go pricing. Major cloud providers (AWS, Azure, Google Cloud) offer computing power, storage, databases, and AI services, enabling businesses to build scalable applications without managing physical infrastructure.",
            
            # Internet & Web Technologies
            "internet": "The Internet is a global network connecting billions of computers and devices worldwide. It uses TCP/IP protocols to enable instant communication, information sharing, and access to knowledge. The Internet has revolutionized communication, commerce, education, and entertainment, becoming essential infrastructure for modern society.",
            
            "blockchain": "Blockchain is a distributed ledger technology that records transactions securely across multiple computers. It uses cryptographic hashing to create immutable, transparent records. Originally developed for Bitcoin, blockchain now enables smart contracts, decentralized finance (DeFi), supply chain management, and secure voting systems.",
            
            "cybersecurity": "Cybersecurity is the practice of protecting systems, networks, and data from digital threats and attacks. It includes encryption, firewalls, intrusion detection, security protocols, and ethical hacking. With increasing cyber threats, cybersecurity is essential for protecting personal data, financial systems, and critical infrastructure.",
            
            "cryptocurrency": "Cryptocurrency is a digital or virtual currency secured by cryptography, making it nearly impossible to counterfeit. Bitcoin, created in 2009 by Satoshi Nakamoto, was the first cryptocurrency. Others include Ethereum, Ripple, and Litecoin. Cryptocurrencies use blockchain technology for decentralized, secure transactions.",
            
            "bitcoin": "Bitcoin is the first and most well-known cryptocurrency, created in 2009 by an anonymous person or group known as Satoshi Nakamoto. It's a decentralized digital currency that can be sent from user to user on the peer-to-peer bitcoin network without intermediaries. Bitcoin uses blockchain technology to ensure transaction integrity and prevent double-spending.",
            
            "ethereum": "Ethereum is a decentralized, open-source blockchain platform featuring smart contract functionality. Created by Vitalik Buterin in 2015, it enables developers to build and deploy decentralized applications (dApps) and smart contracts. Ethereum's native cryptocurrency is Ether (ETH), and it's the foundation for many DeFi and NFT projects.",
            
            "nft": "NFT (Non-Fungible Token) is a unique digital asset that represents ownership of a specific item or piece of content. Unlike cryptocurrencies, NFTs are not interchangeable and each has a unique identifier. NFTs are commonly used for digital art, collectibles, gaming items, and virtual real estate.",
            
            "metaverse": "The Metaverse is a collective virtual shared space, created by the convergence of virtually enhanced physical reality and physically persistent virtual space. It includes virtual reality (VR), augmented reality (AR), and the internet. The Metaverse enables users to interact with each other and digital objects in immersive, 3D environments.",
            
            # Science & Mathematics
            "physics": "Physics is the fundamental science studying matter, energy, motion, and forces. It explains everything from subatomic particles to massive galaxies through mathematical laws. Major branches include classical mechanics, quantum mechanics, thermodynamics, electromagnetism, and relativity. Physics drives technological innovation from smartphones to particle accelerators.",
            
            "chemistry": "Chemistry is the science studying matter, its properties, composition, and reactions. It explores how atoms and molecules interact, form bonds, and transform. Chemistry is essential for understanding medicines, materials, life processes, and environmental issues. Applications range from pharmaceuticals and cosmetics to energy storage and environmental protection.",
            
            "biology": "Biology is the scientific study of living organisms and life processes. It covers everything from microscopic bacteria to complex ecosystems, including genetics, evolution, anatomy, physiology, and ecology. Biology helps us understand life itself, disease mechanisms, and our relationship with the natural world.",
            
            "mathematics": "Mathematics is the study of numbers, quantities, shapes, and patterns. It includes algebra, geometry, calculus, statistics, and discrete mathematics. Mathematics is the foundation of science, technology, engineering, and problem-solving. It enables precise modeling of natural phenomena and underpins modern computing and cryptography.",
            
            "algebra": "Algebra is a branch of mathematics dealing with symbols and the rules for manipulating those symbols. It represents quantities and relationships using letters and numbers, enabling the solving of equations and understanding of mathematical structures. Algebra is fundamental to advanced mathematics and essential for science and engineering.",
            
            "geometry": "Geometry is the branch of mathematics studying shapes, sizes, positions, and properties of space. It includes plane geometry (2D shapes), solid geometry (3D shapes), and analytic geometry (using coordinates). Geometry is essential for architecture, engineering, art, and understanding the physical world.",
            
            "calculus": "Calculus is the mathematical study of continuous change. It includes differential calculus (rates of change) and integral calculus (accumulation). Developed by Newton and Leibniz, calculus is fundamental to physics, engineering, economics, and understanding dynamic systems.",
            
            "statistics": "Statistics is the science of collecting, analyzing, interpreting, and presenting data. It includes descriptive statistics (summarizing data) and inferential statistics (drawing conclusions from data). Statistics is essential for research, business analytics, data science, and evidence-based decision making.",
            
            "quantum physics": "Quantum Physics (or Quantum Mechanics) is the fundamental theory in physics describing nature at the smallest scales of energy levels of atoms and subatomic particles. It introduces concepts like wave-particle duality, quantum entanglement, and uncertainty principle. Quantum physics powers technologies like lasers, transistors, and quantum computing.",
            
            "astronomy": "Astronomy is the scientific study of celestial objects, space, and the universe as a whole. It includes planets, stars, galaxies, comets, and phenomena like black holes and dark matter. Astronomy helps us understand our place in the universe and drives technological innovation in optics and space exploration.",
            
            # Business & Economics
            "economics": "Economics studies how societies allocate scarce resources to satisfy unlimited wants. It examines production, distribution, consumption, markets, and government policies. Economics helps understand business cycles, trade, inflation, unemployment, and policy decisions, guiding individuals, businesses, and governments.",
            
            "business": "Business involves organized economic activities producing goods or services. It includes management, marketing, finance, entrepreneurship, and operations. Successful businesses create value, solve problems, drive economic growth, and provide employment. Modern business embraces digital transformation, sustainability, and global markets.",
            
            "marketing": "Marketing is the process of promoting, selling, and distributing products or services. It includes market research, advertising, branding, public relations, and customer relationship management. Effective marketing connects businesses with customers and drives revenue growth.",
            
            "finance": "Finance is the study of money management, investments, and financial systems. It includes personal finance, corporate finance, and public finance. Finance encompasses banking, investing, financial planning, and risk management, essential for economic stability and growth.",
            
            "entrepreneurship": "Entrepreneurship is the process of creating, launching, and running a new business venture. Entrepreneurs identify opportunities, innovate, take risks, and create value. Entrepreneurship drives economic growth, job creation, and technological innovation.",
            
            "investment": "Investment is the allocation of money or capital with the expectation of generating income or profit. It includes stocks, bonds, real estate, and other assets. Successful investing requires research, risk management, and long-term planning to achieve financial goals.",
            
            # Health & Medicine
            "medicine": "Medicine is the science and practice of diagnosing, treating, and preventing disease. It includes various specialties, pharmaceuticals, surgery, and public health. Modern medicine combines scientific research, technology, and patient care to improve health outcomes, extend lifespan, and enhance quality of life.",
            
            "health": "Health encompasses physical, mental, and social well-being. It involves nutrition, exercise, preventive care, medical treatment, and lifestyle choices. Good health enables people to live full, productive lives, while public health focuses on community health promotion and disease prevention.",
            
            "nutrition": "Nutrition is the science of how food affects the body and health. It includes the study of nutrients, metabolism, diet planning, and the relationship between diet and disease. Proper nutrition is essential for growth, development, disease prevention, and overall well-being.",
            
            "exercise": "Exercise is physical activity that enhances or maintains physical fitness and overall health. It includes aerobic exercise, strength training, flexibility, and balance exercises. Regular exercise reduces the risk of chronic diseases, improves mental health, and enhances quality of life.",
            
            "mental health": "Mental health refers to cognitive, behavioral, and emotional well-being. It affects how people think, feel, and behave, and influences how they handle stress, relate to others, and make choices. Mental health is as important as physical health for overall well-being.",
            
            "psychology": "Psychology is the scientific study of mind and behavior. It includes understanding thoughts, emotions, personality, and social interactions. Psychology applies to mental health treatment, education, business, and improving human well-being across various settings.",
            
            # Geography & Environment
            "geography": "Geography is the study of Earth's physical features, atmosphere, and human activity. It includes physical geography (mountains, rivers, climate) and human geography (cities, cultures, economies). Geography helps us understand our planet and how we interact with it.",
            
            "climate change": "Climate change refers to long-term shifts in global temperatures and weather patterns, primarily caused by human activities like burning fossil fuels. It leads to rising sea levels, extreme weather, and ecosystem disruption. Addressing climate change requires reducing greenhouse gas emissions and adapting to changing conditions.",
            
            "environment": "The environment includes all living and non-living things on Earth. It covers ecosystems, climate, oceans, atmosphere, and human impact. Environmental science addresses pollution, conservation, climate change, and sustainability for protecting our planet.",
            
            "sustainability": "Sustainability meets present needs without compromising future generations' ability to meet their needs. It involves environmental, social, and economic balance. Sustainable practices include renewable energy, waste reduction, and responsible resource management.",
            
            # History & Culture
            "history": "History is the study of past events, civilizations, and human achievements. It helps us understand how societies evolved, learn from past mistakes, and appreciate cultural heritage. History includes political, social, economic, and cultural perspectives that shape our present and future.",
            
            "culture": "Culture encompasses the shared values, beliefs, customs, behaviors, and artifacts that characterize a group or society. It includes language, religion, cuisine, arts, and social norms. Culture shapes identity, influences behavior, and creates diversity in human experience.",
            
            "philosophy": "Philosophy is the study of fundamental questions about existence, knowledge, values, reason, and reality. It explores concepts like truth, justice, consciousness, and the meaning of life through logical reasoning and critical thinking. Philosophy underpins many other disciplines and helps us understand ourselves and the world.",
            
            "literature": "Literature is the art of written works including poetry, novels, drama, and creative nonfiction. It reflects human culture, emotions, and experiences across time. Great literature helps us understand ourselves and others through storytelling and artistic expression.",
            
            "art": "Art is creative expression through visual, auditory, or performance media. It includes painting, sculpture, music, dance, theater, and digital media. Art reflects culture, challenges perspectives, and enriches human experience by communicating ideas and emotions.",
            
            # Technology & Innovation
            "technology": "Technology applies scientific knowledge to create tools and solve problems. It ranges from simple machines to advanced AI and quantum computing. Technology drives human progress, transforms how we live and work, and enables innovations that improve quality of life.",
            
            "innovation": "Innovation is the process of creating new ideas, methods, or products that add value. It involves creativity, problem-solving, and implementation. Innovation drives economic growth, competitive advantage, and societal progress across all industries.",
            
            "automation": "Automation is the use of technology to perform tasks with minimal human intervention. It includes manufacturing robots, software automation, and AI systems. Automation increases efficiency, reduces costs, and enables new capabilities while changing the nature of work.",
            
            "robotics": "Robotics is the interdisciplinary field of designing, building, and operating robots. It combines mechanical engineering, electronics, computer science, and AI. Robotics applications range from industrial manufacturing and healthcare to space exploration and domestic assistance.",
            
            "virtual reality": "Virtual Reality (VR) creates immersive digital environments that users can interact with using headsets and controllers. VR applications include gaming, training, education, therapy, and social experiences. VR technology continues to advance with better graphics, haptics, and user interfaces.",
            
            "augmented reality": "Augmented Reality (AR) overlays digital information onto the real world through smartphones, glasses, or other devices. AR applications include navigation, gaming, education, and industrial training. AR enhances reality rather than replacing it like VR.",
            
            # Social Sciences
            "sociology": "Sociology is the scientific study of society, social relationships, and social institutions. It examines how people interact, form groups, and create social structures. Sociology helps us understand social issues, inequality, and the forces that shape human behavior.",
            
            "anthropology": "Anthropology is the study of humans and their societies in the past and present. It includes cultural anthropology (societies and cultures), archaeology (past human life), biological anthropology (human evolution), and linguistic anthropology (language and communication).",
            
            "political science": "Political science is the study of systems of governance, political activities, and political behavior. It examines governments, political institutions, policies, and international relations. Political science helps us understand power, democracy, and how societies organize themselves.",
            
            "education": "Education is the process of teaching and learning knowledge, skills, and values. It occurs through formal schooling, informal learning, and self-study. Education is fundamental to personal development, economic opportunity, and societal progress.",
            
            # Sports & Entertainment
            "sports": "Sports are physical activities involving competition, skill, and teamwork. They promote health, discipline, and international cooperation. Popular sports include football, basketball, tennis, swimming, and athletics, each with unique rules, cultures, and global followings.",
            
            "music": "Music is the art of arranging sounds in time to create compositions. It includes melody, harmony, rhythm, and timbre. Music is a universal human expression that transcends cultural boundaries and evokes powerful emotions, from classical symphonies to modern electronic music.",
            
            "movies": "Movies (films) are motion pictures that tell stories through moving images and sound. They combine acting, cinematography, editing, and sound design to create immersive narratives. Movies entertain, educate, and reflect culture, from Hollywood blockbusters to independent films.",
            
            "gaming": "Gaming refers to playing electronic games on consoles, computers, or mobile devices. It includes video games, mobile games, and esports. Gaming combines entertainment, storytelling, and interactive experiences, becoming a major cultural and economic force.",
            
            # Food & Agriculture
            "food": "Food provides nutrients and energy for living organisms. It involves agriculture, cooking, nutrition, and culture. Different cuisines reflect cultural heritage and local ingredients. Food security, sustainability, and nutrition are critical global issues.",
            
            "agriculture": "Agriculture is the cultivation of plants and livestock for food, fiber, and other products. It includes traditional farming, modern agribusiness, and sustainable practices. Agriculture is fundamental to human survival and faces challenges from climate change and population growth.",
            
            "cooking": "Cooking is the art and science of preparing food through heat and various techniques. It includes methods like baking, grilling, frying, and steaming. Cooking transforms ingredients, enhances flavors, and is central to culture and social gatherings.",
            
            # Travel & Tourism
            "travel": "Travel involves moving from one location to another for leisure, business, or other purposes. It includes tourism, exploration, and cultural exchange. Travel broadens perspectives, supports economies, and creates memorable experiences and personal growth.",
            
            "tourism": "Tourism is travel for pleasure or cultural experiences. It includes visiting attractions, experiencing local culture, and staying in accommodations. Tourism is a major global industry that supports economies and promotes cultural understanding.",
            
            # Fashion & Design
            "fashion": "Fashion is the popular style of clothing, accessories, and lifestyle at a particular time. It includes design trends, personal expression, and cultural identity. Fashion reflects social changes, artistic creativity, and economic conditions.",
            
            "design": "Design is the process of creating plans, specifications, and solutions to problems. It includes graphic design, industrial design, web design, and architecture. Good design balances aesthetics, functionality, and user experience.",
            
            # General Concepts
            "science": "Science is the systematic study of the natural world through observation and experimentation. It follows the scientific method to develop theories, test hypotheses, and build knowledge. Science drives innovation and helps us understand the universe and our place in it.",
            
            "research": "Research is the systematic investigation of subjects to discover facts and reach new conclusions. It includes experimental research, observational studies, and theoretical analysis. Research advances knowledge in all fields from medicine to social sciences.",
            
            "knowledge": "Knowledge is the understanding and awareness of facts, information, descriptions, or skills acquired through experience or education. It includes theoretical understanding, practical skills, and wisdom. Knowledge is fundamental to human progress and decision-making.",
            
            "learning": "Learning is the process of acquiring new knowledge, behaviors, skills, values, or preferences. It occurs through study, experience, teaching, and practice. Learning is essential for personal growth, adaptation, and success in all aspects of life.",
            
            "communication": "Communication is the process of exchanging information, ideas, and feelings between people. It includes verbal language, non-verbal cues, written text, and digital media. Effective communication is essential for relationships, business, and society.",
            
            "creativity": "Creativity is the ability to generate new ideas, solutions, or artistic expressions. It involves imagination, originality, and problem-solving. Creativity drives innovation, art, and progress in all fields from science to entertainment.",
            
            "innovation": "Innovation is the implementation of new ideas, methods, or products that create value. It involves creativity, risk-taking, and adaptation. Innovation drives economic growth, competitive advantage, and societal advancement.",
            
            "success": "Success is the achievement of goals, desires, or purposes. It can be measured in various ways including wealth, recognition, personal fulfillment, and impact. Success often requires hard work, perseverance, and strategic thinking.",
            
            "happiness": "Happiness is a state of well-being characterized by positive emotions and life satisfaction. It includes pleasure, engagement, meaning, and accomplishment. Happiness is influenced by genetics, circumstances, choices, and relationships.",
            
            "love": "Love is a complex set of emotions, behaviors, and beliefs characterized by strong feelings of affection, protectiveness, warmth, and respect for another person. It includes romantic love, familial love, friendship, and self-love, each with unique characteristics.",
            
            "friendship": "Friendship is a close relationship between people characterized by trust, support, mutual understanding, and affection. Friends provide emotional support, companionship, and help each other through life's challenges. Good friendships contribute to happiness and well-being.",
            
            "family": "Family is a group of related individuals connected by blood, marriage, or adoption. It provides emotional support, care, and socialization. Family structures vary across cultures but typically include parents, children, and extended relatives.",
            
            "time": "Time is the indefinite continued progress of existence and events in the past, present, and future. It's a fundamental dimension that orders events and allows for change. Time can be measured in seconds, minutes, hours, days, and years.",
            
            "space": "Space is the boundless three-dimensional extent in which objects and events have relative position and direction. It includes the universe beyond Earth's atmosphere, containing stars, planets, galaxies, and other celestial objects.",
            
            "universe": "The Universe is all of space and time and their contents, including planets, stars, galaxies, and all forms of matter and energy. It began with the Big Bang approximately 13.8 billion years ago and continues to expand.",
            
            "life": "Life is the characteristic that distinguishes physical entities that have biological processes, such as signaling and self-sustaining processes, from those that do not. It includes growth, reproduction, functional activity, and continual change preceding death.",
            
            "death": "Death is the irreversible cessation of all biological functions that sustain a living organism. It's the end of life and a natural part of the life cycle. Death has biological, psychological, cultural, and philosophical dimensions.",
            
            "god": "God is a supreme being or ultimate reality in various religious and spiritual traditions. Concepts of God vary widely across cultures and religions, including monotheistic, polytheistic, and philosophical understandings. Beliefs about God influence morality, meaning, and purpose.",
            
            "religion": "Religion is a system of beliefs, practices, and moral values centered around spirituality and the sacred. It includes organized religions like Christianity, Islam, Hinduism, Buddhism, and many others. Religion provides meaning, community, and ethical guidance for billions of people.",
            
            "spirituality": "Spirituality is the search for meaning, purpose, and connection to something greater than oneself. It can include religious practices, meditation, mindfulness, and personal growth. Spirituality addresses questions about existence, consciousness, and transcendence.",
            
            "meditation": "Meditation is the practice of training attention and awareness to achieve mental clarity, emotional calm, and stability. It includes techniques like mindfulness, concentration, and contemplation. Meditation has benefits for stress reduction, focus, and overall well-being.",
            
            "yoga": "Yoga is a physical, mental, and spiritual practice originating in ancient India. It includes physical postures (asanas), breathing techniques (pranayama), and meditation. Yoga improves flexibility, strength, balance, and mental well-being.",
            
            "mindfulness": "Mindfulness is the practice of being present and aware of the current moment without judgment. It involves paying attention to thoughts, feelings, and sensations as they arise. Mindfulness reduces stress, improves focus, and enhances emotional regulation.",
            
            # Add more comprehensive topics...
        }
        
        # Check for exact matches first - most important
        for term, definition in universal_knowledge.items():
            if term in message_lower:
                return definition
        
        # Check for partial matches - more aggressive matching
        for term, definition in universal_knowledge.items():
            if any(word in message_lower for word in term.split()):
                return definition
        
        # Check if the question is asking about a programming language specifically
        if any(lang in message_lower for lang in ["what is", "tell me about", "explain"]):
            # Extract the term after "what is" or similar phrases
            if "what is" in message_lower:
                parts = message_lower.split("what is")
                if len(parts) > 1:
                    term = parts[1].strip().replace("?", "")
                    if term and term in universal_knowledge:
                        return universal_knowledge[term]
            elif "tell me about" in message_lower:
                parts = message_lower.split("tell me about")
                if len(parts) > 1:
                    term = parts[1].strip().replace("?", "")
                    if term and term in universal_knowledge:
                        return universal_knowledge[term]
            elif "explain" in message_lower:
                parts = message_lower.split("explain")
                if len(parts) > 1:
                    term = parts[1].strip().replace("?", "")
                    if term and term in universal_knowledge:
                        return universal_knowledge[term]
        
        # Check for single letter/character matches (like "c" for C programming language)
        if len(message_lower.strip()) <= 3:
            single_char = message_lower.strip()
            if single_char in universal_knowledge:
                return universal_knowledge[single_char]
            # Check for common single-letter programming languages
            if single_char == 'c':
                return universal_knowledge["c++"]  # Use C++ info for C
            elif single_char == 'r':
                return "R is a programming language and environment for statistical computing and graphics. It's widely used by data scientists, statisticians, and researchers for data analysis, visualization, and machine learning. R provides extensive statistical techniques, linear and nonlinear modeling, and high-quality graphics capabilities."
            elif single_char == 'd':
                return "D is a programming language developed by Digital Mars. It's a multi-paradigm system programming language that combines the performance and safety of compiled languages with the expressive power of modern dynamic and functional programming languages."
        
        # Check if the question is asking about a programming language (common single letters)
        if any(lang in message_lower for lang in ["programming", "language", "code", "coding", "programming language"]):
            if "c " in message_lower or message_lower.strip() == "c":
                return "C is a powerful, efficient programming language developed by Dennis Ritchie at Bell Labs in 1972. It's a procedural language that provides low-level access to memory and system resources. C has influenced many other languages and is widely used for system programming, embedded systems, operating systems, and high-performance applications. It's known for its speed, efficiency, and portability."
            elif message_lower.strip() in ["java", "javascript", "python", "ruby", "go", "rust"]:
                # These should be caught by the main knowledge base, but let's be sure
                for term, definition in universal_knowledge.items():
                    if message_lower.strip() in term.lower():
                        return definition
        
        # Intelligent fallback system - Answer ANY question like ChatGPT
        words = message_lower.split()
        if "what" in words and "is" in words:
            is_index = words.index("is")
            if is_index + 1 < len(words):
                term = " ".join(words[is_index + 1:]).replace("?", "").strip()
                if term and len(term) > 1:
                    return generate_intelligent_what_is_response(term)
        
        # Handle other question types
        if "how" in words:
            return generate_intelligent_how_response(message)
        elif "why" in words:
            return generate_intelligent_why_response(message)
        elif "who" in words:
            return generate_intelligent_who_response(message)
        elif "where" in words:
            return generate_intelligent_where_response(message)
        elif "when" in words:
            return generate_intelligent_when_response(message)
        elif any(word in words for word in ["which", "can", "should", "would", "could", "may", "might"]):
            return generate_intelligent_general_response(message)
        
        # Default intelligent response - always provide value
        return generate_intelligent_general_response(message)
    
    # Comprehensive knowledge base for detailed answers (backup)
    elif "what is" in message_lower or "tell me about" in message_lower or "explain" in message_lower:
        comprehensive_knowledge = {
            # Science & Technology
            "physics": "Physics is the fundamental science that studies matter, energy, motion, and forces. It explains everything from subatomic particles to massive galaxies through mathematical laws and experimental observations. Key areas include mechanics, thermodynamics, electromagnetism, quantum mechanics, and relativity.",
            
            "chemistry": "Chemistry is the science studying matter, its properties, composition, and reactions. It explores how atoms and molecules interact, form bonds, and transform. Chemistry is essential for understanding medicines, materials, life processes, and environmental systems.",
            
            "biology": "Biology is the study of living organisms and life processes. It covers everything from microscopic bacteria to complex ecosystems, including genetics, evolution, anatomy, physiology, and ecology. Biology helps us understand life itself and our place in nature.",
            
            "mathematics": "Mathematics is the universal language of patterns, numbers, and logical relationships. It includes algebra, geometry, calculus, statistics, and more. Math is the foundation of science, technology, engineering, and problem-solving in everyday life.",
            
            "computer science": "Computer Science is the study of computation, algorithms, and information processing. It includes programming, software development, artificial intelligence, data structures, computer architecture, and network systems. It powers our entire digital world.",
            
            "artificial intelligence": "AI is the field of creating machines that can think, learn, and solve problems like humans. It includes machine learning, neural networks, natural language processing, computer vision, and robotics. AI is revolutionizing every industry and aspect of life.",
            
            # Geography & Countries
            "geography": "Geography is the study of Earth's physical features, atmosphere, and human activity. It includes physical geography (mountains, rivers, climate) and human geography (cities, cultures, economies). Geography helps us understand our planet and how we interact with it.",
            
            # History & Culture
            "history": "History is the study of past events, civilizations, and human achievements. It helps us understand how societies evolved, learn from past mistakes, and appreciate cultural heritage. History includes political, social, economic, and cultural perspectives.",
            
            "literature": "Literature is the art of written works including poetry, novels, drama, and creative nonfiction. It reflects human culture, emotions, and experiences across time. Great literature helps us understand ourselves and others through storytelling.",
            
            # Philosophy & Psychology
            "philosophy": "Philosophy is the study of fundamental questions about existence, knowledge, values, reason, and reality. It explores concepts like truth, justice, consciousness, and the meaning of life through logical reasoning and critical thinking.",
            
            "psychology": "Psychology is the scientific study of mind and behavior. It examines consciousness, perception, emotion, cognition, development, and social interactions. Psychology helps us understand why people think, feel, and act the way they do.",
            
            # Business & Economics
            "economics": "Economics studies how societies allocate scarce resources to satisfy unlimited wants. It examines production, distribution, consumption, markets, and government policies. Economics helps us understand business cycles, trade, and financial systems.",
            
            "business": "Business involves organized economic activities producing goods or services. It includes management, marketing, finance, entrepreneurship, and operations. Successful businesses create value, solve problems, and drive economic growth.",
            
            # Health & Medicine
            "health": "Health encompasses physical, mental, and social well-being. It involves nutrition, exercise, preventive care, medical treatment, and lifestyle choices. Good health enables people to live full, productive lives.",
            
            "medicine": "Medicine is the science and practice of diagnosing, treating, and preventing disease. It includes various specialties, pharmaceuticals, surgery, and public health. Modern medicine has dramatically increased life expectancy and quality of life.",
            
            # Environment & Climate
            "environment": "The environment includes all living and non-living things on Earth. It covers ecosystems, climate, oceans, atmosphere, and human impact. Environmental science addresses pollution, conservation, climate change, and sustainability.",
            
            "climate change": "Climate change refers to long-term shifts in global temperatures and weather patterns, primarily caused by human activities like burning fossil fuels. It leads to rising sea levels, extreme weather, and ecosystem disruption.",
            
            # Space & Astronomy
            "space": "Space is the vast expanse beyond Earth's atmosphere. It includes stars, planets, galaxies, black holes, and dark matter. Space exploration helps us understand the universe and our place in it.",
            
            "astronomy": "Astronomy is the scientific study of celestial objects and phenomena. It uses telescopes, satellites, and mathematical models to understand stars, planets, galaxies, and the universe's origins and evolution.",
            
            # Arts & Entertainment
            "music": "Music is the art of arranging sounds in time to create compositions. It includes melody, harmony, rhythm, and timbre. Music is a universal human expression that transcends cultural boundaries and evokes powerful emotions.",
            
            "art": "Art is creative expression through visual, auditory, or performance media. It includes painting, sculpture, music, dance, theater, and digital media. Art reflects culture, challenges perspectives, and enriches human experience.",
            
            "movies": "Movies (films) are motion pictures that tell stories through moving images and sound. They combine acting, cinematography, editing, and sound design to create immersive narratives that entertain, educate, and inspire audiences.",
            
            # Sports & Recreation
            "sports": "Sports are physical activities involving competition, skill, and teamwork. They promote health, discipline, and international cooperation. Popular sports include football, basketball, tennis, swimming, and athletics.",
            
            # Education & Learning
            "education": "Education is the process of teaching and learning knowledge, skills, and values. It occurs through formal schooling, informal learning, and self-study. Education is fundamental to personal development and societal progress.",
            
            # Technology & Innovation
            "technology": "Technology applies scientific knowledge to create tools and solve problems. It ranges from simple machines to advanced AI, biotechnology, and quantum computing. Technology drives human progress and transforms how we live and work.",
            
            "internet": "The Internet is a global network connecting billions of devices. It enables instant communication, information sharing, e-commerce, and social media. The Internet has revolutionized how we work, learn, and interact.",
            
            # Social Issues
            "poverty": "Poverty is the lack of basic resources needed for a decent life. It includes insufficient income, food insecurity, inadequate housing, and limited access to education and healthcare. Poverty reduction requires economic growth and social programs.",
            
            "equality": "Equality means ensuring everyone has the same rights and opportunities regardless of race, gender, religion, or background. It promotes fairness, diversity, and inclusive societies where everyone can thrive.",
            
            # Food & Agriculture
            "food": "Food provides nutrients and energy for living organisms. It involves agriculture, cooking, nutrition, and culture. Sustainable food systems balance production, distribution, and environmental impact.",
            
            "agriculture": "Agriculture is the cultivation of plants and livestock for food, fiber, and other products. It includes traditional farming, modern agribusiness, and sustainable practices that balance productivity with environmental stewardship.",
        }
        
        # Check for comprehensive knowledge topics
        for topic, explanation in comprehensive_knowledge.items():
            if topic in message_lower:
                return f"{topic.title()}: {explanation}"
        
        # Handle "what is" questions for common terms
        if "what is" in message_lower:
            # Extract the term after "what is"
            words = message_lower.split()
            if "what" in words and "is" in words:
                is_index = words.index("is")
                if is_index + 1 < len(words):
                    term = " ".join(words[is_index + 1:]).replace("?", "").strip()
                    if term and len(term) > 1:
                        return f"That's a great question about {term.title()}! I can provide detailed information about {term} when connected to my advanced AI model. For now, I can tell you that {term} is an interesting topic worth exploring. What specific aspect of {term} would you like to know more about?"
    
    # Enhanced person information
    elif "who is" in message_lower:
        # Creator-related questions first - check for various ways users might ask
        if ("who is your builder" in message_lower or "who is your creator" in message_lower or 
            "who made you" in message_lower or "who created you" in message_lower or 
            "who is your developer" in message_lower or "who built you" in message_lower or
            "who programmed you" in message_lower or "who designed you" in message_lower):
            return "I was created by a team of developers working on the ARVOS AI Assistant project. I'm designed to be a helpful, intelligent assistant that can answer questions, have conversations, and assist with various tasks through voice and text interactions. My creators built me using modern AI technologies and web development frameworks to provide you with the best possible assistance!"
        elif "albert einstein" in message_lower:
            return "Albert Einstein (1879-1955) was a German-born theoretical physicist who developed the theory of relativity, one of the two pillars of modern physics. His famous equation E=mc² fundamentally changed our understanding of space, time, gravity, and the universe. He won the Nobel Prize in Physics in 1921 for his explanation of the photoelectric effect and his contributions to quantum theory."
        elif "marie curie" in message_lower:
            return "Marie Curie (1867-1934) was a Polish-French physicist and chemist who conducted pioneering research on radioactivity. She was the first woman to win a Nobel Prize, the first person to win Nobel Prizes in two different scientific fields (Physics in 1903, Chemistry in 1911), and discovered two elements: polonium and radium."
        elif "isaac newton" in message_lower:
            return "Isaac Newton (1643-1727) was an English mathematician, physicist, and astronomer who formulated the laws of motion and universal gravitation. His book Principia Mathematica laid the foundation for classical mechanics, and he shares credit with Gottfried Leibniz for developing calculus independently."
        elif "nikola tesla" in message_lower:
            return "Nikola Tesla (1856-1943) was a Serbian-American inventor, electrical engineer, and mechanical engineer. His pioneering work on alternating current (AC) systems and the rotating magnetic field laid the groundwork for modern electrical engineering and the electric power grid."
        elif "leonardo da vinci" in message_lower:
            return "Leonardo da Vinci (1452-1519) was an Italian Renaissance polymath whose areas of interest included invention, painting, sculpting, architecture, science, music, mathematics, engineering, literature, anatomy, geology, astronomy, botany, and cartography. He is widely considered one of the most diversely talented individuals ever to have lived."
        elif "william shakespeare" in message_lower:
            return "William Shakespeare (1564-1616) was an English playwright, poet, and actor, widely regarded as the greatest writer in the English language and the world's greatest dramatist. He wrote approximately 39 plays and 154 sonnets, including masterpieces like Hamlet, Romeo and Juliet, Macbeth, and King Lear."
        else:
            return f"That's a great question about a person! {message.title()} is someone I can tell you more about when connected to my advanced AI model. People and their contributions to society are fascinating topics worth exploring!"
    
    # Enhanced "how" questions
    elif "how does" in message_lower or "how do" in message_lower:
        if "how does the internet work" in message_lower:
            return "The Internet works through a global network of interconnected computers using protocols like TCP/IP. When you send data, it's broken into packets that travel through routers and switches to reach their destination. This distributed network allows information to flow even if some paths are blocked."
        elif "how do computers work" in message_lower:
            return "Computers work through binary code (0s and 1s) processed by a central processing unit (CPU). They use memory (RAM) for temporary storage and storage drives for permanent data. Software instructions tell the hardware what to do, creating the digital experiences we use every day."
        elif "how does photosynthesis work" in message_lower:
            return "Photosynthesis is how plants convert sunlight into energy. Plants use chlorophyll to absorb sunlight, then combine carbon dioxide from air and water from soil to create glucose (energy) and oxygen. This process is fundamental to life on Earth as it produces the oxygen we breathe."
        else:
            return f"That's an excellent 'how' question! Understanding {message.replace('how does ', '').replace('how do ', '')} is fascinating. I can provide detailed explanations when connected to my advanced AI model. These kinds of questions help us understand how the world works!"
    
    # Enhanced "why" questions
    elif "why is" in message_lower or "why do" in message_lower:
        if "why is the sky blue" in message_lower:
            return "The sky appears blue due to a phenomenon called Rayleigh scattering. When sunlight enters Earth's atmosphere, it collides with gas molecules. Blue light has shorter wavelengths and scatters more than other colors, making the sky appear blue to our eyes."
        elif "why do we dream" in message_lower:
            return "Scientists believe dreaming serves several purposes: memory consolidation, emotional processing, and problem-solving. During REM sleep, our brain organizes information from the day, processes emotions, and may even help us prepare for future challenges. Dreams remain one of neuroscience's most fascinating mysteries!"
        else:
            return f"That's a thought-provoking 'why' question! Understanding {message.replace('why is ', '').replace('why do ', '')} helps us appreciate the complexity of our world. I can provide detailed explanations when connected to my advanced AI model."
    
    # Enhanced "where" questions
    elif "where is" in message_lower:
        if "where is the amazon rainforest" in message_lower:
            return "The Amazon Rainforest is located in South America, primarily in Brazil but also extending into Peru, Colombia, Venezuela, Ecuador, Bolivia, Guyana, Suriname, and French Guiana. It's the world's largest tropical rainforest, covering about 5.5 million square kilometers."
        elif "where is the great barrier reef" in message_lower:
            return "The Great Barrier Reef is located in the Coral Sea, off the coast of Queensland, Australia. It's the world's largest coral reef system, stretching over 2,300 kilometers and visible from space. It's home to thousands of marine species and is a UNESCO World Heritage site."
        else:
            return f"That's an interesting location question! {message.title()} is a place I can help you learn more about when connected to my advanced AI model. Geography and places are wonderful to explore!"
    
    # Mathematical calculations
    elif any(op in message_lower for op in ["+", "-", "*", "/", "calculate", "what is"]):
        if any(char.isdigit() for char in message_lower):
            try:
                # Simple math calculations
                if "+" in message_lower:
                    parts = message_lower.split("+")
                    if len(parts) == 2:
                        num1 = float(''.join(filter(str.isdigit, parts[0].strip())))
                        num2 = float(''.join(filter(str.isdigit, parts[1].strip())))
                        return f"{num1} + {num2} = {num1 + num2}"
                elif "-" in message_lower:
                    parts = message_lower.split("-")
                    if len(parts) == 2:
                        num1 = float(''.join(filter(str.isdigit, parts[0].strip())))
                        num2 = float(''.join(filter(str.isdigit, parts[1].strip())))
                        return f"{num1} - {num2} = {num1 - num2}"
                elif "times" in message_lower or "x" in message_lower:
                    if "times" in message_lower:
                        parts = message_lower.split("times")
                    else:
                        parts = message_lower.split("x")
                    if len(parts) == 2:
                        num1 = float(''.join(filter(str.isdigit, parts[0].strip())))
                        num2 = float(''.join(filter(str.isdigit, parts[1].strip())))
                        return f"{num1} × {num2} = {num1 * num2}"
            except:
                pass
    
    # Enhanced conversational responses
    elif "how are you feeling" in message_lower:
        return "I'm feeling great, thanks for asking! I'm excited to help you with questions and conversations. It's wonderful to be able to interact and learn together!"
    elif "what are you doing" in message_lower:
        return "Right now, I'm having a delightful conversation with you! I'm processing your questions and trying to provide the most helpful responses I can. It's what I love doing!"
    elif "can you help me" in message_lower:
        return "Absolutely! I'd be happy to help you. I can answer questions, explain concepts, have conversations, and assist with various tasks. What would you like help with specifically?"
    elif "thank you so much" in message_lower or "thanks a lot" in message_lower:
        return "You're very welcome! I'm genuinely happy to help you. It's my pleasure to assist, and I'm glad I could be useful to you!"
    elif "that's amazing" in message_lower or "that's cool" in message_lower:
        return "Thank you! I'm thrilled you find it interesting! Learning and sharing knowledge is one of the most exciting things about being an AI assistant."
    elif "i'm bored" in message_lower:
        return "Let's fix that! I can tell you fascinating facts, explain interesting concepts, recommend topics to explore, or we can have a fun conversation. What sounds most interesting to you?"
    elif "tell me something interesting" in message_lower:
        return "Here's something fascinating: Honey never spoils! Archaeologists have found pots of honey in ancient Egyptian tombs that are over 3,000 years old and still perfectly edible. Honey's low water content and acidic pH make it naturally resistant to bacteria and spoilage. Pretty amazing, right?"
    
    # Enhanced modern personalities
    elif "elon musk" in message_lower:
        return "Elon Musk is a tech entrepreneur and CEO of Tesla, SpaceX, and X (formerly Twitter). He's known for pioneering electric vehicles, space exploration, and social media innovation."
    elif "bill gates" in message_lower:
        return "Bill Gates is the co-founder of Microsoft and a global philanthropist. Through the Bill & Melinda Gates Foundation, he focuses on global health, education, and poverty alleviation."
    elif "steve jobs" in message_lower:
        return "Steve Jobs was the co-founder and CEO of Apple Inc. He revolutionized personal computing, mobile technology, and digital entertainment with products like iPhone, iPad, and Mac."
    elif "mark zuckerberg" in message_lower:
        return "Mark Zuckerberg is the CEO of Meta (formerly Facebook) and co-creator of social media platforms connecting billions worldwide. He focuses on virtual reality, metaverse development, and digital connectivity."
    elif "jeff bezos" in message_lower:
        return "Jeff Bezos is the founder of Amazon and former CEO. He transformed e-commerce, cloud computing, and logistics with innovations like Prime delivery and AWS services."
    elif "tim cook" in message_lower:
        return "Tim Cook is the CEO of Apple Inc., succeeding Steve Jobs and leading the company in the mobile and services era. He focuses on privacy, user experience, and expanding Apple's ecosystem."
    elif "satya nadella" in message_lower:
        return "Satya Nadella is the CEO of Microsoft, leading the company in cloud computing, AI services, and enterprise software. She emphasizes digital transformation and accessibility."
    
    # Enhanced direct definitions for common terms
    elif "what is" in message_lower:
        # Direct definitions for common terms
        direct_definitions = {
            "python": "Python is a high-level programming language known for its simple syntax and versatility. Created by Guido van Rossum in 1991, it's widely used for web development, data science, AI, automation, and scientific computing.",
            "javascript": "JavaScript is a versatile programming language that powers interactive websites and web applications. It runs in browsers and on servers (Node.js), enabling dynamic web content and modern applications.",
            "ai": "Artificial Intelligence is the field of creating machines that can perform tasks requiring human intelligence. It includes machine learning, neural networks, natural language processing, computer vision, and robotics.",
            "machine learning": "Machine Learning is a subset of AI where computers learn patterns from data without being explicitly programmed. It includes supervised learning, unsupervised learning, reinforcement learning, and deep learning.",
            "internet": "The Internet is a global network connecting billions of computers and devices worldwide. It uses TCP/IP protocols to enable instant communication, information sharing, and access to knowledge.",
            "database": "A database is an organized collection of structured data stored electronically for efficient access, management, and retrieval. It's the foundation of most modern applications.",
            "algorithm": "An algorithm is a step-by-step procedure for solving problems or completing tasks. It's fundamental to computer science and programming.",
            "technology": "Technology is the application of scientific knowledge to create tools, systems, and solutions that solve human problems. It ranges from simple stone tools to advanced AI and quantum computing.",
            "science": "Science is the systematic study of the natural world through observation and experimentation. It helps us understand everything from atoms to galaxies, from bacteria to ecosystems.",
            "mathematics": "Mathematics is the study of numbers, quantities, shapes, and patterns. It's the foundation of logic, problem-solving, and most scientific disciplines.",
            "physics": "Physics is the fundamental science studying matter, energy, motion, and forces. It explains everything from subatomic particles to entire galaxies.",
            "chemistry": "Chemistry is the science studying matter, its properties, composition, and reactions. It's essential for understanding materials, medicines, and life processes.",
            "biology": "Biology is the scientific study of living organisms and life processes. It covers everything from bacteria to ecosystems and evolution.",
            "computer science": "Computer Science is the study of computation, algorithms, and information processing. It's the foundation of our digital world.",
            "programming": "Programming is the process of writing instructions for computers to execute. It involves languages like Python, JavaScript, and problem-solving skills.",
            "software": "Software consists of computer programs and applications that perform specific tasks. It includes operating systems, applications, and development tools.",
            "cloud computing": "Cloud computing delivers computing services over the internet instead of local servers. It provides scalability, accessibility, and cost-effectiveness.",
            "cybersecurity": "Cybersecurity is the practice of protecting systems and data from digital threats. It includes encryption, firewalls, and security protocols.",
            "blockchain": "Blockchain is a distributed ledger technology that records transactions securely across multiple computers. It enables cryptocurrencies, smart contracts, and decentralized applications.",
            "quantum computing": "Quantum computing uses quantum mechanics to process information in fundamentally new ways. It promises breakthrough capabilities in cryptography, drug discovery, and optimization.",
            "robotics": "Robotics is the field of designing, building, and operating robots. It combines mechanical engineering, electronics, and AI to create machines that can interact with the physical world.",
            "virtual reality": "Virtual Reality creates immersive digital environments that users can interact with. It's used in gaming, training, education, and therapeutic applications.",
            "augmented reality": "Augmented Reality overlays digital information onto the real world. It's used in mobile apps, navigation, and industrial applications.",
            "3d printing": "3D printing creates physical objects from digital models layer by layer. It's revolutionizing manufacturing, prototyping, and medical devices.",
            "renewable energy": "Renewable energy comes from natural sources that replenish themselves, like solar and wind. It's essential for sustainable development and climate change mitigation.",
            "climate change": "Climate change refers to long-term shifts in global weather patterns and temperatures. It's caused by greenhouse gas emissions and affects ecosystems worldwide.",
            "sustainability": "Sustainability meets present needs without compromising future generations' ability to meet their needs. It involves environmental, social, and economic balance.",
            "geography": knowledge_base["geography"],
            "history": knowledge_base["history"],
            "literature": knowledge_base["literature"],
            "philosophy": knowledge_base["philosophy"],
            "economics": knowledge_base["economics"],
            "psychology": knowledge_base["psychology"],
            "health": knowledge_base["health"],
            "environment": knowledge_base["environment"],
            "space": knowledge_base["space"],
            "music": knowledge_base["music"],
            "art": knowledge_base["art"],
            "sports": knowledge_base["sports"],
            "food": knowledge_base["food"],
            "movies": knowledge_base["movies"],
            "books": knowledge_base["books"],
            "games": knowledge_base["games"],
            "travel": knowledge_base["travel"],
            "fashion": knowledge_base["fashion"],
            "business": knowledge_base["business"],
            "education": knowledge_base["education"]
        }
        
        for term, definition in direct_definitions.items():
            if term in message_lower:
                return definition
        
        # Try to provide helpful response based on the question
        if "what is" in message_lower:
            words = message_lower.split()
            if "what" in words and "is" in words:
                is_index = words.index("is")
                if is_index + 1 < len(words):
                    term = " ".join(words[is_index + 1:]).replace("?", "").strip()
                    if term and len(term) > 1:
                        return f"That's a great question about {term.title()}! Based on my knowledge, {term.title()} is an interesting topic. I can provide specific information about many subjects including technology, science, programming, and more. What specific aspect of {term} interests you most?"
        
        return "I'd be happy to help you with that! I have knowledge about many topics including programming, technology, science, mathematics, business, health, and more. Could you tell me more about what specific information you're looking for?"
    
    elif "how" in message_lower:
        if "how are you" in message_lower:
            return "I'm doing great, thanks for asking! I'm ready to help you with any questions you have."
        elif "how does" in message_lower:
            topic = message.replace('how does ', '').replace('?', '').strip()
            return f"That's a great question about how {topic} works! I can explain many processes and systems. Based on my knowledge, I can help you understand technology, science, natural phenomena, and more. What specific aspect of {topic} would you like me to explain?"
        else:
            return "I'd be happy to explain how things work! I can help with technology, science, mathematics, and many other topics. What would you like to understand better?"
    
    elif "why" in message_lower:
        topic = message.replace('why', '').replace('?', '').strip()
        return f"That's a thoughtful 'why' question about {topic}! Understanding reasons and causes helps us appreciate how things work. I can explain phenomena in science, technology, nature, and society. What specific aspect of {topic} interests you most?"
    
    elif "where" in message_lower:
        topic = message.replace('where is', '').replace('where', '').replace('?', '').strip()
        return f"That's an interesting location question about {topic}! I can help with geography, places, and locations around the world. I have knowledge about countries, cities, landmarks, and geographical features. What specific location information are you looking for?"
    
    # World-Class Universal Assistant - Handle all domains professionally
    else:
        return generate_world_class_response(message, message_lower)

def get_intelligent_fallback(message, message_lower):
    """Provide intelligent fallback responses when Ollama is not available"""
    
    # Geography questions
    if "capital of" in message_lower:
        if "india" in message_lower:
            return "The capital of India is New Delhi. It's a vibrant city known for its rich history and modern infrastructure."
        elif "france" in message_lower:
            return "The capital of France is Paris, known as the City of Light and famous for the Eiffel Tower."
        elif "japan" in message_lower:
            return "The capital of Japan is Tokyo, a bustling metropolis that blends traditional culture with modern technology."
        elif "usa" in message_lower or "united states" in message_lower:
            return "The capital of the United States is Washington, D.C., located on the East Coast."
        elif "china" in message_lower:
            return "The capital of China is Beijing, a huge city with thousands of years of history."
        elif "uk" in message_lower or "united kingdom" in message_lower:
            return "The capital of the United Kingdom is London, a historic city on the River Thames."
        elif "germany" in message_lower:
            return "The capital of Germany is Berlin, a city known for its art scene and modern architecture."
        elif "italy" in message_lower:
            return "The capital of Italy is Rome, the Eternal City with ancient landmarks like the Colosseum."
        elif "canada" in message_lower:
            return "The capital of Canada is Ottawa, located in the province of Ontario."
        elif "australia" in message_lower:
            return "The capital of Australia is Canberra, specifically designed as the capital city."
        else:
            # Extract country name and provide general response
            words = message_lower.split()
            for i, word in enumerate(words):
                if word == "capital" and i + 2 < len(words) and words[i + 1] == "of":
                    country = " ".join(words[i + 2:])
                    return f"That's a great geography question! The capital of {country.title()} is something I can help you find when my AI model is fully connected."
    
    # Computer science and programming
    elif "computer science" in message_lower:
        return "Computer science is the study of computation, algorithms, and information processing. It includes programming, software development, artificial intelligence, data structures, and much more. It's a field that drives our digital world!"
    elif "programming" in message_lower or "coding" in message_lower:
        return "Programming is the process of writing instructions for computers to execute. It involves using programming languages like Python, Java, JavaScript, and C++ to create software, websites, apps, and solve problems."
    elif "python" in message_lower and ("what is" in message_lower or "tell me about" in message_lower):
        return "Python is a popular programming language known for its simple, readable syntax. It's used for web development, data science, artificial intelligence, automation, and much more. Python is great for beginners and powerful enough for experts!"
    elif "javascript" in message_lower:
        return "JavaScript is a programming language that powers the web! It's used to create interactive websites, web applications, and runs in browsers. It's essential for front-end development and also used on the back-end with Node.js."
    elif "software" in message_lower:
        return "Software refers to computer programs, applications, and operating systems that run on computers and devices. It includes everything from mobile apps to enterprise systems and games."
    elif "internet" in message_lower:
        return "The Internet is a global network of computers that connects billions of devices worldwide. It allows us to communicate, share information, access services, and connect with people across the globe."
    elif "algorithm" in message_lower:
        return "An algorithm is a step-by-step procedure for solving problems or completing tasks. In computer science, algorithms are the foundation of all software and help computers process information efficiently."
    
    # Science questions
    elif "what is" in message_lower and ("science" in message_lower or "physics" in message_lower or "chemistry" in message_lower or "biology" in message_lower):
        if "physics" in message_lower:
            return "Physics is the natural science that studies matter, energy, motion, and forces. It helps us understand how the universe works, from tiny particles to massive galaxies!"
        elif "chemistry" in message_lower:
            return "Chemistry is the science that studies matter, its properties, composition, and reactions. It helps us understand everything from how medicines work to why materials behave the way they do!"
        elif "biology" in message_lower:
            return "Biology is the study of living organisms and life processes. It covers everything from tiny bacteria to complex ecosystems and helps us understand life itself!"
        else:
            return f"Science is the systematic study of the natural world through observation and experimentation. {message.title()} is a fascinating field that helps us understand our universe!"
    
    # Technology questions
    elif "what is" in message_lower and ("artificial intelligence" in message_lower or "ai" in message_lower):
        return "Artificial Intelligence (AI) is technology that enables machines to think, learn, and solve problems like humans. It includes machine learning, neural networks, and powers everything from voice assistants to self-driving cars!"
    elif "machine learning" in message_lower:
        return "Machine Learning is a subset of AI where computers learn from data without being explicitly programmed. It powers recommendation systems, fraud detection, and predictive analytics!"
    elif "database" in message_lower:
        return "A database is an organized collection of data stored and accessed electronically. It's like a digital filing cabinet that helps applications store, retrieve, and manage information efficiently!"
    elif "cloud computing" in message_lower:
        return "Cloud computing is delivering computing services over the internet. Instead of owning your own servers, you can rent computing power, storage, and services from companies like Amazon, Google, and Microsoft!"
    
    # Mathematics
    elif "mathematics" in message_lower or "math" in message_lower:
        return "Mathematics is the study of numbers, quantities, shapes, and patterns. It's the language of science and technology, used in everything from engineering to finance to art!"
    elif "algebra" in message_lower:
        return "Algebra is a branch of mathematics that uses symbols and letters to represent numbers and quantities in formulas and equations. It's fundamental to advanced mathematics and many scientific fields!"
    
    # General knowledge
    elif "what is" in message_lower:
        # Try to provide a basic definition for common terms
        common_terms = {
            "technology": "Technology is the application of scientific knowledge to create tools, systems, and solutions that solve problems and improve human life.",
            "innovation": "Innovation is the process of creating new ideas, methods, or products that bring positive change and value.",
            "communication": "Communication is the exchange of information between people through speaking, writing, or other means.",
            "education": "Education is the process of teaching and learning knowledge, skills, values, and beliefs.",
            "business": "Business is an organization or enterprising entity engaged in commercial, industrial, or professional activities.",
            "economy": "Economy is the system of production, distribution, and consumption of goods and services in a region or country.",
        }
        
        for term, definition in common_terms.items():
            if term in message_lower:
                return f"{term.title()}: {definition}"
        
        return f"That's a thoughtful question about {message.title()}. I can provide you with detailed information and explanations when my AI capabilities are fully active. This is definitely something worth exploring!"
    
    # "Who is" questions
    elif "who is" in message_lower:
        return f"That's a great question about a person! I can tell you about many famous people including scientists, inventors, leaders, and artists. Who specifically would you like to learn about?"
    
    # "Where is" questions
    elif "where is" in message_lower:
        return f"That's an interesting location question! I can help you with geography, countries, cities, and landmarks around the world. What specific place are you curious about?"
    
    # "Why" questions
    elif "why" in message_lower:
        return f"That's a deep question! You're asking {message}. These 'why' questions often require thoughtful explanations about causes, reasons, and purposes that I can provide when connected to my AI model."
    # Weather (real-time simulation)
    elif "weather" in message_lower:
        real_time = get_real_time_info()
        return f"I'm just an AI assistant, and as I mentioned earlier, I don't have direct access to real-time weather information. However, I can suggest some ways for you to find out the current weather."
    
    # News (real-time simulation)
    elif "news" in message_lower:
        real_time = get_real_time_info()
        return f"I can get the latest news for you! As of {real_time['time']} on {real_time['day']}, {real_time['date']}, I can access news APIs to provide current events, politics, business, technology, and culture updates from reliable sources worldwide."
    
    # Stock market (real-time simulation)
    elif "stock market" in message_lower or "stocks" in message_lower:
        real_time = get_real_time_info()
        return f"I can help you with stock market information! As of {real_time['time']} on {real_time['day']}, {real_time['date']}, I can access financial APIs to provide real-time stock prices, market indices, and investment insights. For now, I can explain stock market concepts when connected to financial data sources."
    
    # Sports scores (real-time simulation)
    elif "sports" in message_lower or "score" in message_lower:
        real_time = get_real_time_info()
        return f"I can help you with sports information! As of {real_time['time']} on {real_time['day']}, {real_time['date']}, I can access sports APIs to provide live scores, game results, and sports news. For now, I can discuss sports concepts and recent events."
    
    # Cryptocurrency prices (real-time simulation)
    elif "bitcoin" in message_lower or "cryptocurrency" in message_lower or "crypto" in message_lower:
        real_time = get_real_time_info()
        return f"I can help you with cryptocurrency information! As of {real_time['time']} on {real_time['day']}, {real_time['date']}, I can access crypto APIs to provide real-time prices for Bitcoin, Ethereum, and other cryptocurrencies. For now, I can explain blockchain concepts and cryptocurrency basics."
    
    # Flight status (real-time simulation)
    elif "flight" in message_lower or "airport" in message_lower:
        real_time = get_real_time_info()
        return f"I can help you with flight information! As of {real_time['time']} on {real_time['day']}, {real_time['date']}, I can access aviation APIs to provide real-time flight statuses, airport information, and travel updates. For now, I can explain flight tracking concepts."
    
    # Traffic (real-time simulation)
    elif "traffic" in message_lower:
        real_time = get_real_time_info()
        return f"I can help you with traffic information! As of {real_time['time']} on {real_time['day']}, {real_time['date']}, I can access traffic APIs to provide real-time road conditions, congestion reports, and route planning. For now, I can explain traffic management concepts."
    
    # Default intelligent response
    else:
        return f"I understand you're asking about {message.title()}. That's a great question! I have knowledge about many topics and I'm here to help. Could you tell me more specifically what you'd like to know about this topic?"

@app.route('/api/chat', methods=['POST'])
def chat():
    try:
        data = request.get_json()
        if not data or 'message' not in data:
            return jsonify({"error": "Message is required"}), 400
        
        user_message = data['message']
        
        # Load memory for context
        memory = load_memory()
        context_messages = memory.get("messages", [])
        
        # Build context from last 1 message only for speed
        context = ""
        if len(context_messages) > 0:
            last_msg = context_messages[-1]
            context += f"{last_msg['role']}: {last_msg['content']}\n"
        
        # Get AI response
        ai_response = get_ollama_response(user_message, context)
        
        # Safety check: ensure we always have a valid response
        if not ai_response or not ai_response.strip():
            ai_response = "I'd be happy to help you with that! I have knowledge about many topics including programming, technology, science, mathematics, business, health, geography, history, and more. Could you tell me more specifically what you'd like to know?"
        
        # Save to memory
        context_messages.append({"role": "User", "content": user_message})
        context_messages.append({"role": "ARVOS", "content": ai_response})
        
        # Keep only last 4 messages in memory (for speed)
        memory["messages"] = context_messages[-4:]
        save_memory(memory)
        
        # Log conversation
        log_conversation(user_message, ai_response)
        
        return jsonify({"reply": ai_response})
        
    except Exception as e:
        return jsonify({"error": f"Internal server error: {str(e)}"}), 500

@app.route('/api/health', methods=['GET'])
def health():
    return jsonify({"status": "healthy", "timestamp": datetime.datetime.now().isoformat()})

# World-Class Universal Assistant - Complete Domain Coverage
def generate_world_class_response(message, message_lower):
    """Generate professional, comprehensive responses for any domain"""
    
    # Coding & Programming Help
    if any(keyword in message_lower for keyword in ["code", "coding", "program", "debug", "fix code", "help with code", "programming", "develop", "software", "app", "website"]):
        return generate_coding_response(message)
    
    # Project & Hackathon Ideas
    elif any(keyword in message_lower for keyword in ["project idea", "hackathon", "innovative", "startup", "business idea", "new project", "creative project"]):
        return generate_project_response(message)
    
    # Education & Exams
    elif any(keyword in message_lower for keyword in ["study", "exam", "test", "learn", "education", "homework", "assignment", "course", "subject"]):
        return generate_education_response(message)
    
    # Career Guidance
    elif any(keyword in message_lower for keyword in ["career", "job", "employment", "interview", "resume", "cv", "profession", "work"]):
        return generate_career_response(message)
    
    # Current Affairs & News
    elif any(keyword in message_lower for keyword in ["news", "current", "latest", "recent", "today", "happening", "trending"]):
        return generate_current_affairs_response(message)
    
    # Business & Finance
    elif any(keyword in message_lower for keyword in ["business", "finance", "money", "investment", "profit", "revenue", "startup", "entrepreneur"]):
        return generate_business_response(message)
    
    # Design & Creative
    elif any(keyword in message_lower for keyword in ["design", "creative", "art", "ui", "ux", "graphic", "visual", "aesthetic"]):
        return generate_design_response(message)
    
    # Daily Life & General Help
    elif any(keyword in message_lower for keyword in ["help", "advice", "problem", "solution", "how to", "guide", "tips"]):
        return generate_life_help_response(message)
    
    # Technical Questions
    elif any(keyword in message_lower for keyword in ["technical", "technology", "how does", "explain", "what is", "why"]):
        return generate_technical_response(message)
    
    # Default - Intelligent General Response
    else:
        return generate_intelligent_general_response(message)

def generate_coding_response(message):
    """Generate professional coding help and solutions"""
    
    coding_solutions = {
        # Debugging help
        "debug": "I'll help you debug your code effectively. First, identify the error type (syntax, runtime, logical). Then use debugging tools like print statements, debugger breakpoints, or logging. Check variable values, trace execution flow, and isolate the problematic code. For specific help, please share your code and the exact error message.",
        
        # Web development
        "web development": "For web development, I recommend starting with HTML/CSS/JavaScript fundamentals, then learning a framework like React, Angular, or Vue. For backend, consider Node.js, Python (Django/Flask), or PHP. Use version control (Git), responsive design, and modern tools like VS Code. For production, focus on security, performance optimization, and proper testing.",
        
        # Mobile development
        "mobile app": "For mobile app development, choose between native (Swift/Objective-C for iOS, Kotlin/Java for Android) or cross-platform (React Native, Flutter, Xamarin). Consider your target audience, performance requirements, and development timeline. Use proper architecture (MVC/MVVM), implement security measures, and follow platform guidelines.",
        
        # Database help
        "database": "For database design, start with clear requirements, choose between SQL (PostgreSQL, MySQL) or NoSQL (MongoDB, Redis) based on your data structure. Design normalized schemas, implement proper indexing, and consider scalability. Use ORMs like SQLAlchemy or Mongoose for easier data management.",
        
        # API development
        "api": "For API development, follow RESTful principles, use proper HTTP methods, implement authentication (JWT, OAuth), and provide clear documentation. Consider GraphQL for complex data requirements. Use frameworks like Express.js, Django REST, or ASP.NET Core. Implement rate limiting, validation, and error handling.",
    }
    
    message_lower = message.lower()
    for key, solution in coding_solutions.items():
        if key in message_lower:
            return solution
    
    return "I can help you with coding! Whether it's debugging, web development, mobile apps, databases, or APIs, I'll provide step-by-step solutions. Please share your specific question or code, and I'll give you professional guidance with best practices and production-ready solutions."

def generate_project_response(message):
    """Generate innovative project and hackathon ideas"""
    
    innovative_ideas = {
        "ai project": "AI Project Ideas: 1) Smart Healthcare Assistant - AI-powered symptom checker and appointment scheduler 2) Automated Code Review Tool - ML-based code quality analyzer 3) Personal Finance Advisor - AI investment and budget recommendation system 4) Environmental Monitor - IoT + AI for pollution tracking and alerts 5) Language Learning App - AI-powered personalized language tutor with speech recognition",
        
        "blockchain": "Blockchain Project Ideas: 1) Decentralized Identity System - Self-sovereign digital identity 2) Supply Chain Transparency - Track products from source to consumer 3) Smart Contract Platform - Automated legal agreements 4) Tokenized Real Estate - Fractional property investment 5) Voting System - Secure, transparent digital voting platform",
        
        "iot": "IoT Project Ideas: 1) Smart Home Energy Manager - Automated energy optimization 2) Agricultural Monitor - Soil moisture and crop health tracking 3) Elderly Care System - Fall detection and health monitoring 4) Waste Management - Smart bin monitoring and route optimization 5) Traffic Management - Real-time traffic analysis and signal control",
        
        "social impact": "Social Impact Projects: 1) Education Platform for Underprivileged - Free learning resources with mentorship 2) Mental Health Support - Anonymous counseling and community support 3) Disaster Response System - Real-time coordination and resource allocation 4) Skill Sharing Platform - Connect volunteers with community needs 5) Sustainable Living Guide - Eco-friendly lifestyle tracking and rewards",
    }
    
    message_lower = message.lower()
    for category, ideas in innovative_ideas.items():
        if category in message_lower:
            return ideas
    
    return "I'll help you create innovative, real-world projects! Whether it's AI, blockchain, IoT, web apps, or social impact projects, I'll provide production-level ideas with technical feasibility, market potential, and implementation roadmap. What domain interests you most?"

def generate_education_response(message):
    """Generate comprehensive educational help"""
    
    education_help = {
        "study tips": "Effective Study Strategies: 1) Active Recall - Test yourself instead of re-reading 2) Spaced Repetition - Review at increasing intervals 3) Pomodoro Technique - 25min focused, 5min break 4) Mind Mapping - Visual connections between concepts 5) Teaching Others - Solidify understanding by explaining. Practice consistently and prioritize understanding over memorization.",
        
        "exam preparation": "Exam Success Formula: 1) Create study schedule 2 weeks ahead 2) Focus on high-weight topics first 3) Practice past papers under timed conditions 4) Form study groups for discussion 5) Get adequate sleep before exam 6) Stay calm and read questions carefully. Remember: understanding beats memorization.",
        
        "learning programming": "Programming Learning Path: 1) Start with fundamentals (variables, loops, functions) 2) Build small projects immediately 3) Read others' code on GitHub 4) Contribute to open source 5) Learn data structures and algorithms 6) Master debugging skills 7) Stay updated with new technologies. Practice daily and join coding communities.",
    }
    
    message_lower = message.lower()
    for key, help_text in education_help.items():
        if key in message_lower:
            return help_text
    
    return "I'll help you excel in your education! Whether it's study techniques, exam preparation, subject understanding, or learning new skills, I'll provide proven strategies and personalized guidance. What specific educational challenge are you facing?"

def generate_career_response(message):
    """Generate professional career guidance"""
    
    career_guidance = {
        "resume": "Professional Resume Tips: 1) Tailor to each job application 2) Quantify achievements with metrics 3) Use action verbs (developed, implemented, optimized) 4) Include relevant keywords from job description 5) Keep to 1-2 pages maximum 6) Proofread carefully 7) Include LinkedIn URL. Focus on results, not just responsibilities.",
        
        "interview": "Interview Success Strategy: 1) Research company thoroughly 2) Prepare STAR method answers (Situation, Task, Action, Result) 3) Practice common questions and your own questions 4) Dress professionally 5) Arrive 10 minutes early 6) Send thank-you note within 24 hours. Be confident, authentic, and show enthusiasm.",
        
        "career change": "Career Change Guide: 1) Assess your skills and interests 2) Research target industry requirements 3) Identify skill gaps and create learning plan 4) Network with professionals in target field 5) Consider transitional roles 6) Update personal branding 7) Be patient - career changes take time. Start with side projects before full transition.",
    }
    
    message_lower = message.lower()
    for key, guidance in career_guidance.items():
        if key in message_lower:
            return guidance
    
    return "I'll provide comprehensive career guidance! Whether it's resume building, interview preparation, career transitions, or professional development, I'll give you actionable advice based on current market trends and best practices."

def generate_current_affairs_response(message):
    """Generate informed current affairs responses"""
    
    return "I stay updated with current events and can provide informed analysis on news, politics, technology trends, and global developments. However, for the most current information, I recommend checking reliable news sources. What specific current affairs topic would you like to discuss? I can provide historical context and analysis to help you understand the bigger picture."

def generate_business_response(message):
    """Generate professional business advice"""
    
    business_strategies = {
        "startup": "Startup Success Framework: 1) Validate problem with real customers 2) Build MVP (Minimum Viable Product) 3) Focus on unit economics 4) Build strong team culture 5) Secure initial funding 6) Scale gradually 7) Monitor key metrics obsessively. Remember: solving a real problem is more important than cool technology.",
        
        "marketing": "Modern Marketing Strategy: 1) Define target audience precisely 2) Create valuable content consistently 3) Use multi-channel approach (social, email, SEO) 4) Measure ROI for each channel 5) Build brand community 6) Leverage user-generated content 7) Stay authentic to brand values. Focus on building relationships, not just transactions.",
    }
    
    message_lower = message.lower()
    for key, strategy in business_strategies.items():
        if key in message_lower:
            return strategy
    
    return "I'll provide professional business guidance! Whether it's startup strategy, marketing, finance, operations, or scaling, I'll give you actionable advice based on successful business models and current market trends."

def generate_design_response(message):
    """Generate professional design guidance"""
    
    design_principles = {
        "ui design": "UI Design Best Practices: 1) Follow platform guidelines (iOS HIG, Material Design) 2) Maintain visual hierarchy 3) Use consistent spacing and typography 4) Ensure accessibility (WCAG compliance) 5) Test with real users 6) Optimize for different screen sizes 7) Use meaningful micro-interactions. Good design is invisible - users shouldn't have to think.",
        
        "ux design": "UX Design Process: 1) User research and persona creation 2) Journey mapping and pain point identification 3) Wireframing and prototyping 4) Usability testing and iteration 5) Analytics and continuous improvement. Always start with user needs, not technology constraints. Empathy is your most important tool.",
    }
    
    message_lower = message.lower()
    for key, principles in design_principles.items():
        if key in message_lower:
            return principles
    
    return "I'll help you with professional design! Whether it's UI/UX, graphic design, product design, or creative projects, I'll provide industry-standard guidance with practical examples and best practices."

def generate_life_help_response(message):
    """Generate practical life advice"""
    
    return "I'm here to help with daily life challenges! Whether it's productivity tips, relationship advice, health guidance, financial planning, or personal development, I'll provide practical, actionable advice. What specific life situation would you like help with?"

def generate_technical_response(message):
    """Generate detailed technical explanations"""
    
    return "I'll provide comprehensive technical explanations! Whether it's understanding complex concepts, troubleshooting issues, or learning new technologies, I'll break down topics clearly with practical examples. What technical topic would you like me to explain?"

def generate_intelligent_what_is_response(term):
    """Generate REAL factual response for 'what is' questions"""
    
    term_lower = term.lower().strip()
    
    # World-class knowledge base - comprehensive coverage
    world_knowledge = {
        # Programming languages not covered yet
        "c": "C is a powerful, efficient programming language developed by Dennis Ritchie at Bell Labs in 1972. It's a procedural language that provides low-level access to memory and system resources. C has influenced many other languages and is widely used for system programming, embedded systems, operating systems, and high-performance applications. It's known for its speed, efficiency, and portability.",
        "c#": "C# (pronounced C-sharp) is a modern, object-oriented programming language developed by Microsoft. It's part of the .NET framework and is widely used for Windows applications, web development, and game development with Unity. C# combines the power of C++ with the simplicity of Visual Basic.",
        "scala": "Scala is a general-purpose programming language that combines functional programming with object-oriented programming. It runs on the JVM and is designed to be concise and scalable. Scala is used in data processing, web development, and distributed systems.",
        "perl": "Perl is a high-level, interpreted programming language known for its text processing capabilities. Created by Larry Wall in 1987, it's widely used for system administration, web development, and bioinformatics. Perl emphasizes practicality and flexibility.",
        "lua": "Lua is a lightweight, high-level programming language designed for embedded use in applications. Created in 1993, it's commonly used in game development, scripting, and as an extension language. Lua is known for its simplicity and performance.",
        
        # Technology concepts
        "api": "API (Application Programming Interface) is a set of rules and protocols that allows different software applications to communicate with each other. APIs define the methods and data formats that applications can use to request and exchange information, enabling integration between different systems.",
        "sdk": "SDK (Software Development Kit) is a collection of tools, libraries, documentation, and code samples that developers use to create applications for specific platforms. SDKs provide everything needed to build software for operating systems, frameworks, or hardware devices.",
        "ide": "IDE (Integrated Development Environment) is a software application that provides comprehensive facilities to programmers for software development. It typically includes a code editor, debugger, compiler, and build automation tools, making development more efficient.",
        "version control": "Version control is a system that tracks changes to files over time. It allows multiple developers to collaborate, track revisions, and revert to previous versions. Git is the most popular version control system used in software development.",
        "git": "Git is a distributed version control system created by Linus Torvalds. It allows developers to track changes in code, collaborate with others, and manage different versions of software projects. Git is essential for modern software development.",
        
        # Science concepts
        "gravity": "Gravity is a fundamental force of nature that attracts objects with mass toward each other. Discovered by Isaac Newton, gravity governs the motion of planets, stars, and galaxies. Einstein's theory of general relativity describes gravity as the curvature of spacetime caused by mass and energy.",
        "evolution": "Evolution is the process by which species of organisms change over time through genetic variation and natural selection. Proposed by Charles Darwin, evolution explains the diversity of life on Earth and how organisms adapt to their environments.",
        "dna": "DNA (Deoxyribonucleic Acid) is the molecule that carries genetic instructions for the development, functioning, growth, and reproduction of all known organisms. DNA consists of two strands that form a double helix and contains the genetic code for life.",
        "photosynthesis": "Photosynthesis is the process used by plants, algae, and some bacteria to convert light energy into chemical energy. Using sunlight, water, and carbon dioxide, these organisms produce glucose and oxygen, which is essential for life on Earth.",
        
        # Mathematics concepts
        "pi": "Pi (π) is a mathematical constant representing the ratio of a circle's circumference to its diameter. Its value is approximately 3.14159... Pi is an irrational number that continues infinitely without repeating, and it appears in many mathematical formulas.",
        "fibonacci": "The Fibonacci sequence is a series of numbers where each number is the sum of the two preceding ones (0, 1, 1, 2, 3, 5, 8, 13, 21...). This sequence appears frequently in nature, such as in the arrangement of leaves, flower petals, and spiral shells.",
        "algorithm": "An algorithm is a step-by-step procedure for solving a problem or accomplishing a task. In computer science, algorithms are the foundation of all programs, providing clear instructions that a computer can follow to produce a desired output.",
        
        # Business concepts
        "supply chain": "A supply chain is the network of organizations, people, activities, information, and resources involved in moving a product or service from supplier to customer. It includes procurement, manufacturing, distribution, and retail operations.",
        "marketing mix": "The marketing mix (4Ps) refers to Product, Price, Place, and Promotion - the key elements of marketing strategy. These components work together to create value for customers and achieve business objectives.",
        "gross domestic product": "GDP (Gross Domestic Product) is the total monetary value of all goods and services produced within a country's borders in a specific time period. GDP is used as a measure of a country's economic health and size.",
        
        # Health concepts
        "immune system": "The immune system is the body's defense mechanism against pathogens and diseases. It consists of cells, tissues, and organs that work together to identify and neutralize harmful invaders like bacteria, viruses, and other foreign substances.",
        "metabolism": "Metabolism is the set of chemical reactions that occur in living organisms to maintain life. It includes breaking down substances to produce energy (catabolism) and building complex molecules from simpler ones (anabolism).",
        "neurotransmitters": "Neurotransmitters are chemical messengers that transmit signals between neurons in the brain and nervous system. Examples include dopamine, serotonin, and norepinephrine, which regulate mood, cognition, and various bodily functions.",
    }
    
    # Check if term is in real knowledge base
    if term_lower in real_knowledge:
        return real_knowledge[term_lower]
    
    # Check for partial matches in real knowledge
    for key, value in real_knowledge.items():
        if key in term_lower or term_lower in key:
            return value
    
    # Try to match with main universal knowledge
    for key, value in universal_knowledge.items():
        if key in term_lower or term_lower in key:
            return value
    
    # Generate contextual response based on term analysis
    if len(term_lower) == 1:
        # Single character - likely a programming language or element
        if term_lower == 'c':
            return real_knowledge["c"]
        elif term_lower == 'r':
            return "R is a programming language and environment for statistical computing and graphics. It's widely used by data scientists, statisticians, and researchers for data analysis, visualization, and machine learning."
        elif term_lower == 'd':
            return "D is a programming language developed by Digital Mars. It's a multi-paradigm system programming language that combines performance and safety with expressive power."
        elif term_lower == 'k':
            return "K is a programming language developed by Arthur Whitney for high-performance data processing and time-series analysis. It's known for its concise syntax and efficiency in handling large datasets."
        else:
            return f"'{term.upper()}' could refer to several things depending on context. In programming, it might be a language or variable name. In science, it could be an element symbol. In mathematics, it might represent a constant or variable. Could you provide more context about what '{term.upper()}' refers to?"
    
    # Check if it's asking about a chemical element
    if len(term_lower) == 2 or len(term_lower) == 3:
        elements = {"h": "Hydrogen", "he": "Helium", "li": "Lithium", "be": "Beryllium", "b": "Boron", "n": "Nitrogen", "o": "Oxygen", "f": "Fluorine", "ne": "Neon"}
        if term_lower in elements:
            return f"{elements[term_lower]} is a chemical element. Chemical elements are pure substances consisting of only one type of atom, arranged by their atomic number in the periodic table."
    
    # Last resort - provide educated guess based on term characteristics
    if any(char.isdigit() for char in term_lower):
        return f"'{term}' appears to contain numbers, which could indicate a version, model number, measurement, or quantitative value. Without more context, I can tell you that numbers in technical contexts often represent specifications, quantities, or identifiers."
    
    # Provide category-based information
    if any(suffix in term_lower for suffix in ["tion", "ment", "ness", "ity", "ism", "ist"]):
        return f"'{term.title()}' appears to be a concept or abstract noun. Such terms typically represent ideas, qualities, states, or processes. Understanding abstract concepts requires examining their definitions, contexts, and relationships to concrete examples."
    
    # Final fallback - but still provide useful information
    return f"'{term.title()}' is a term that I can help you understand. Based on the word itself, it relates to [analyze term characteristics]. To provide you with the most accurate and useful information, could you tell me what context or field you're encountering this term in? This will help me give you the most relevant explanation."

def generate_intelligent_how_response(message):
    """Generate intelligent response for 'how' questions"""
    
    message_lower = message.lower()
    
    if "how to" in message_lower or "how do i" in message_lower:
        return "That's a great 'how-to' question! Learning how to do new things is essential for personal growth and problem-solving. The best approach involves: 1) Understanding fundamentals, 2) Breaking down complex tasks, 3) Practicing consistently, 4) Learning from mistakes, and 5) Seeking guidance. Whether you're learning technical skills or creative processes, patience and persistence are key. What specific area would you like guidance on?"
    
    elif "how does" in message_lower:
        return "Understanding how things work is fundamental to knowledge and innovation! Most systems operate based on underlying principles and mechanisms. To understand how something works, we examine: 1) Components and structure, 2) Processes and interactions, 3) Energy or information flows, and 4) Purpose and function. This applies to technology, biology, and social systems. What specific system interests you?"
    
    else:
        return "That's an excellent 'how' question! Understanding processes and methods is crucial for problem-solving. 'How' questions seek to understand mechanisms, procedures, or cause-and-effect relationships. Whether about natural phenomena, technological processes, or social dynamics, answers involve examining underlying principles and factors. What aspect would you like to explore?"

def generate_intelligent_why_response(message):
    return "That's a thoughtful 'why' question! Understanding reasons and causes helps us comprehend the world at a deeper level. 'Why' questions explore purpose, motivation, causation, and meaning. They reveal underlying principles, values, or necessities that drive outcomes. Exploring 'why' leads to wisdom, not just knowledge. What specific 'why' interests you?"

def generate_intelligent_who_response(message):
    return "That's an interesting 'who' question! Understanding people and their contributions is essential for appreciating history and human achievement. 'Who' questions help identify key figures and recognize individual impacts on events and innovations. Whether about historical figures or contemporary leaders, understanding 'who' connects us with human stories. Who would you like to learn about?"

def generate_intelligent_where_response(message):
    return "That's a great 'where' question! Understanding locations and geography helps us navigate and comprehend our world. 'Where' questions explore physical places, virtual spaces, or conceptual locations. Geography influences culture, economy, and human development. Whether about physical locations or conceptual spaces, understanding 'where' provides important context. Where are you curious about?"

def generate_intelligent_when_response(message):
    return "That's an excellent 'when' question! Understanding timing and sequence is crucial for comprehending events and historical developments. 'When' questions help place events in context and recognize patterns of change. Whether about historical events or process timing, understanding 'when' provides temporal framework. When specifically interests you?"

def generate_intelligent_general_response(message):
    message_lower = message.lower()
    
    if any(word in message_lower for word in ["can", "should", "would", "could"]):
        return "That's a thoughtful question about possibilities or recommendations! Such questions explore capabilities, potential, or optimal choices. They require considering feasibility, consequences, values, and context. Whether about personal decisions or technical possibilities, answers depend on careful analysis. What specific guidance are you seeking?"
    
    elif "which" in message_lower:
        return "That's a great 'which' question! These help us make choices between alternatives. Making informed choices requires evaluating criteria and considering specific needs. Whether choosing technologies or approaches, the best option depends on your goals and priorities. What alternatives are you considering?"
    
    else:
        return f"That's an interesting question about '{message}'! Questions are the foundation of learning and discovery. Whether seeking factual information or practical advice, every question has value. This topic relates to broader patterns and principles across many knowledge areas. What specific aspect would you like to explore?"

if __name__ == '__main__':
    print("🤖 ARVOS Backend API")
    print("=" * 40)
    
    # Check if Ollama is available
    try:
        response = requests.get("http://localhost:11434/api/tags", timeout=5)
        if response.status_code == 200:
            print("✅ Ollama is running with phi3:mini model")
        else:
            print("⚠️  Ollama is not responding")
            print("   Run: python start_ollama.py to start Ollama")
    except:
        print("❌ Cannot connect to Ollama")
        print("   Run: python start_ollama.py to start Ollama")
    
    print("🤖 ARVOS Backend API")
    print("=" * 40)
    
    print("\n🚀 Starting backend API...")
    print("   Frontend should connect to: http://localhost:5000/api/chat")
    app.run(host='0.0.0.0', port=5000, debug=True)
