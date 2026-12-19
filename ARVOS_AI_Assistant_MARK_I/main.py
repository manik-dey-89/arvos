import datetime
import json
import os
import re
import urllib.parse
import webbrowser
import PyPDF2
import openpyxl
import pytesseract
import pyttsx3
import requests
import speech_recognition as sr
import spotipy
from PIL import Image
from bs4 import BeautifulSoup
from docx import Document
from dotenv import load_dotenv
from googleapiclient.discovery import build
from langchain_core.prompts import ChatPromptTemplate
from langchain_ollama import OllamaLLM
from spotipy.oauth2 import SpotifyClientCredentials


file_path = None

# Global memory for storing last scanned content and actions
scanned_file_content = None
last_action = None

# Initialize Text-to-Speech engine
engine = pyttsx3.init()
engine.setProperty('rate', 175)
engine.setProperty('volume', 0.9)

# Load environment variables from .env file
load_dotenv()
# Retrieve API keys
YOUTUBE_API_KEY = os.getenv('YOUTUBE_API_KEY')
SPOTIFY_CLIENT_ID = os.getenv('SPOTIFY_CLIENT_ID')
SPOTIFY_CLIENT_SECRET = os.getenv('SPOTIFY_CLIENT_SECRET')
OPENWEATHERMAP_API_KEY = os.getenv("OPENWEATHERMAP_API_KEY")
NEWS_API_KEY = os.getenv("NEWS_API_KEY")

print("YouTube API Key Loaded:", YOUTUBE_API_KEY is not None)  # Should print True if loaded correctly
print("Spotify Client ID Loaded:", SPOTIFY_CLIENT_ID is not None)  # Should print True if loaded correctly
print("Weather Report API Key Loaded:", OPENWEATHERMAP_API_KEY is not None)  # Should print True if loaded correctly
print("News API Key Loaded:", NEWS_API_KEY is not None)  # Should print True if loaded correctly

# Spotify API setup
sp = spotipy.Spotify(auth_manager=SpotifyClientCredentials(
    client_id=SPOTIFY_CLIENT_ID,
    client_secret=SPOTIFY_CLIENT_SECRET
))

# Global variables for memory, conversation history, and preferences
chatStr = ""
memory_file = "assistant_memory.json"
voice_print_file = "voice_print.txt"
default_style = "polite"
input_mode = "voice"  # Default mode is voice input

# Load persistent memory (key-value details)
def load_memory():
    if os.path.exists(memory_file):
        with open(memory_file, "r") as file:
            return json.load(file)
    return {}

# Save persistent memory
def save_memory(memory):
    with open(memory_file, "w") as file:
        json.dump(memory, file, indent=4)

# Load voice_print from file
def load_voice_print():
    if os.path.exists(voice_print_file):
        with open(voice_print_file, "r") as file:
            return file.read().strip()
    return None

# Save voice_print to file
def save_voice_print(voice_print):
    with open(voice_print_file, "w") as file:
        file.write(voice_print)

# Initialize memory and voice_print
memory = load_memory()
owner_voice_print = load_voice_print()

# Function for AI-based conversation using OllamaLLM
def chat(query):
    global chatStr
    print(chatStr)

    template = """
    Use the following conversation history and question to generate a helpful and polite response.

    Conversation history:
    {context}

    Question: {question}

    Response:
    """

    try:
        # Initialize the Ollama model
        model = OllamaLLM(model="phi3:mini")
        prompt = ChatPromptTemplate.from_template(template)
        chain = prompt | model

        # Update context
        chatStr += f"User: {query}\n"

        # Run the model chain with context and query
        response = chain.invoke({
            "context": chatStr,
            "question": query
        })

        chatStr += f"ARVOS: {response}\n"
        say(response)
        print(f"ARVOS: {response}")

        # Optional: Save the conversation
        if not os.path.exists("OllamaResponses"):
            os.mkdir("OllamaResponses")
        with open("OllamaResponses/chat_log.txt", "a") as f:
            f.write(f"User: {query}\nARVOS: {response}\n\n")

    except Exception as e:
        say("Sorry, I'm having trouble responding to that. Please try again.")
        print(f"Error during chat: {e}")

# Handle mode switching
def switch_mode(mode):
    global input_mode
    if mode == "text":
        input_mode = "text"
        say("Switched to text input mode.")
    elif mode == "voice":
        input_mode = "voice"
        say("Switched to voice input mode.")

# Handle quit and reset commands
def handle_control_commands(query):
    global chatStr

    if "you can rest" in query.lower():
        say("Goodbye! Shutting down.")
        exit()

    if "aries reset present chat memory" in query.lower():
        chatStr = ""
        say("I've cleared the current chat memory. Persistent memories remain intact.")
        return True

    if "aries chat with me via text" in query.lower():
        switch_mode("text")
        return True

    if "aries chat with me via voice input" in query.lower():
        switch_mode("voice")
        return True

    return False

# Memory handling commands
def handle_memory(query):
    global memory
    if "remember" in query.lower():
        # Extract the detail to remember
        detail = query.lower().replace("remember", "").strip()
        if ":" in detail:
            key, value = map(str.strip, detail.split(":", 1))
            memory[key] = value
            save_memory(memory)
            say(f"I will remember your {key}: {value}")
        else:
            say("Please provide the detail in the format 'remember key: value'.")
        return True
    for key, value in memory.items():
        if key in query.lower():
            say(f"I remember your {key}: {value}")
            return True
    if "forget everything" in query.lower():
        memory = {}
        save_memory(memory)
        say("I've forgotten everything you told me.")
        return True
    return False

# Load memory and only announce it when specifically requested
def announce_memory_on_request():
    global memory
    if memory:
        remembered_items = "\n".join([f"{k}: {v}" for k, v in memory.items()])
        say(f"Here's what I recall:\n{remembered_items}")
    else:
        say("I don't remember anything yet. Please tell me what to remember.")

import logging

# Configure detailed logging for voice recognition
logging.basicConfig(level=logging.DEBUG, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
voice_logger = logging.getLogger('voice_recognition')

# Global variables for best microphone selection
best_mic_index = None
mic_calibration_done = False


def list_available_microphones():
    """List all available microphones with detailed info"""
    print("\n=== Available Microphones ===")
    mic_list = sr.Microphone.list_microphone_names()
    for idx, name in enumerate(mic_list):
        print(f"  [{idx}] {name}")
    print("============================\n")
    return mic_list


def select_best_microphone():
    """Smart microphone selection - finds the best available input device"""
    global best_mic_index
    mic_list = sr.Microphone.list_microphone_names()
    
    # Prioritize microphones with common keywords
    priority_keywords = ["microphone", "mic", "input", "headset", "earbuds", "audio"]
    best_score = -1
    selected_index = None
    
    for idx, name in enumerate(mic_list):
        name_lower = name.lower()
        score = 0
        for keyword in priority_keywords:
            if keyword in name_lower:
                score += 1
        if score > best_score:
            best_score = score
            selected_index = idx
    
    # If no priority mics found, use default (0)
    if selected_index is None and len(mic_list) > 0:
        selected_index = 0
    
    best_mic_index = selected_index
    
    if best_mic_index is not None and best_mic_index < len(mic_list):
        voice_logger.info(f"Selected microphone: [{best_mic_index}] {mic_list[best_mic_index]}")
    else:
        voice_logger.warning("Could not detect any microphones!")
    return best_mic_index


def calibrate_microphone(recognizer, source, duration=2):
    """Calibrate recognizer to ambient noise"""
    global mic_calibration_done
    voice_logger.info(f"Calibrating for ambient noise (duration: {duration}s)...")
    recognizer.adjust_for_ambient_noise(source, duration=duration)
    mic_calibration_done = True
    voice_logger.info(f"Calibration complete. Energy threshold set to: {recognizer.energy_threshold:.2f}")
    return recognizer.energy_threshold


def run_voice_diagnostics():
    """Run complete voice system diagnostics"""
    print("\n" + "=" * 60)
    print("           ARVOS VOICE SYSTEM DIAGNOSTICS")
    print("=" * 60)
    
    # 1. List microphones
    mics = list_available_microphones()
    
    # 2. Test best microphone
    if best_mic_index is not None:
        print(f"Selected Microphone: [{best_mic_index}] {mics[best_mic_index]}")
    else:
        print("Warning: No microphone selected!")
        select_best_microphone()
    
    # 3. Test recognition
    print("\n--- Testing Voice Recognition ---")
    test_recognizer = sr.Recognizer()
    try:
        test_mic = sr.Microphone(device_index=best_mic_index)
        with test_mic as source:
            print("Testing ambient noise calibration...")
            threshold = calibrate_microphone(test_recognizer, source, duration=1)
            print(f"Set energy threshold: {threshold}")
            print("\nOkay, please say something for testing...")
            audio = test_recognizer.listen(source, timeout=5, phrase_time_limit=3)
            test_text = test_recognizer.recognize_google(audio)
            print(f"? Recognized: '{test_text}'")
    except sr.WaitTimeoutError:
        print("? Timeout - no speech detected")
    except sr.UnknownValueError:
        print("? Could not understand speech")
    except Exception as e:
        print(f"? Error: {type(e).__name__}: {e}")
    
    print("\n" + "=" * 60)


# Voice recognition with smart microphone and calibration
def recognize_owner():
    global owner_voice_print, best_mic_index
    
    if not owner_voice_print:
        say("I need to record your voice to recognize you as my owner. Please say 'This is my voice' clearly.")
        
        if best_mic_index is None:
            select_best_microphone()
            
        r = sr.Recognizer()
        r.dynamic_energy_threshold = True
        
        try:
            with sr.Microphone(device_index=best_mic_index) as source:
                calibrate_microphone(r, source, duration=2)
                voice_logger.info("Listening for owner voice print...")
                audio = r.listen(source, timeout=15, phrase_time_limit=5)
                owner_voice_print = r.recognize_google(audio, language="en-in")
                save_voice_print(owner_voice_print)
                say("Thank you. Your voice is now saved as my owner's voice.")
                voice_logger.info(f"Owner voice print recorded: {owner_voice_print}")
        except Exception as e:
            voice_logger.error(f"Failed to record owner voice: {e}")
            say("I couldn't record your voice. Please try again.")
            return False
    return True


def is_owner(voice_input):
    return voice_input and owner_voice_print and owner_voice_print.lower() in voice_input.lower()


# Dynamic talking styles
def change_style(style):
    global default_style
    # Get available voices
    voices = engine.getProperty('voices')

    # Define settings for each style (fixed volume to valid range 0.0-1.0)
    style_settings = {
        "polite": {"rate": 150, "volume": 0.9, "voice_index": 0},
        "casual": {"rate": 190, "volume": 0.9, "voice_index": 1},
        "formal": {"rate": 120, "volume": 0.9, "voice_index": 2}
    }

    style_key = style.lower()
    if style_key in style_settings:
        settings = style_settings[style_key]
        engine.setProperty('rate', settings['rate'])
        engine.setProperty('volume', settings['volume'])
        # Change voice if available
        if voices and len(voices) > settings['voice_index']:
            engine.setProperty('voice', voices[settings['voice_index']].id)
        default_style = style_key
        say(f"Style changed to {style_key}.")
        return True
    else:
        say("I'm sorry, I don't recognize that style. Please choose one from the available options.")
        return False


# Function to make the assistant speak
def say(text):
    try:
        engine.say(text)
        engine.runAndWait()
    except Exception as e:
        voice_logger.error(f"Text-to-speech error: {e}")


# Robust function to listen to user input via microphone
def takeVoiceCommand(max_retries=3):
    global best_mic_index, mic_calibration_done
    
    if best_mic_index is None:
        select_best_microphone()
        
    for attempt in range(max_retries):
        try:
            recognizer = sr.Recognizer()
            recognizer.dynamic_energy_threshold = True
            recognizer.pause_threshold = 1.0  # Shorter pause for better responsiveness
            recognizer.phrase_threshold = 0.3
            recognizer.non_speaking_duration = 0.5
            
            with sr.Microphone(device_index=best_mic_index) as source:
                # Calibrate on first attempt
                if attempt == 0 or not mic_calibration_done:
                    calibrate_microphone(recognizer, source, duration=1)
                
                print(f"\n[Attempt {attempt+1}/{max_retries}] Listening...")
                audio = recognizer.listen(
                    source, 
                    timeout=12, 
                    phrase_time_limit=10
                )
                
                print("Recognizing...")
                query = recognizer.recognize_google(audio, language="en-in")
                print(f"? User said: {query}")
                voice_logger.info(f"Recognized command: {query}")
                return query
                
        except sr.WaitTimeoutError:
            voice_logger.warning("WaitTimeout: No speech detected. Retrying...")
            if attempt == max_retries -1:
                print("No input detected after multiple attempts.")
                return ""
            
        except sr.UnknownValueError:
            voice_logger.warning("UnknownValueError: Could not understand speech. Retrying...")
            if attempt == max_retries -1:
                print("Sorry, I didn't catch that after multiple tries.")
                return ""
            
        except sr.RequestError as e:
            voice_logger.error(f"RequestError: Could not reach Google API: {e}")
            say("I'm having trouble connecting to the speech service. Please check your internet.")
            return ""
            
        except OSError as e:
            voice_logger.error(f"OSError: Microphone issue: {e}")
            # Try re-selecting microphone
            select_best_microphone()
            mic_calibration_done = False
            
        except Exception as e:
            voice_logger.error(f"Unexpected error in takeVoiceCommand: {type(e).__name__}: {e}")
            if attempt == max_retries -1:
                return ""
    
    return ""

def takeTextCommand():
    return input("Enter your command: ")

def play_on_youtube(search_query):
    try:
        # YouTube API integration for accurate video retrieval
        youtube = build('youtube', 'v3', developerKey=YOUTUBE_API_KEY)
        search_response = youtube.search().list(q=search_query, part='snippet', type='video', maxResults=1).execute()
        if search_response['items']:
            video_id = search_response['items'][0]['id']['videoId']
            video_url = f'https://www.youtube.com/watch?v={video_id}'
            webbrowser.open(video_url)
            say(f"Playing {search_query} on YouTube, Sir!")
        else:
            say("Sorry, I couldn't find the video on YouTube.")
    except Exception as e:
        say("An error occurred while trying to play the video on YouTube.")

def play_on_spotify(search_query):
    try:
        # Spotify API integration for accurate song retrieval
        results = sp.search(q=search_query, type='track', limit=1)
        if results['tracks']['items']:
            track = results['tracks']['items'][0]
            track_url = track['external_urls']['spotify']
            webbrowser.open(track_url)
            say(f"Playing {search_query} on Spotify, Sir!")
        else:
            say("Sorry, I couldn't find the track on Spotify.")
    except Exception as e:
        say("An error occurred while trying to play the track on Spotify.")

# Weather Report
def get_current_weather(city):
    """
    Fetches the current weather report for the given city.
    """
    base_url = "https://api.openweathermap.org/data/2.5/weather"
    params = {"q": city, "appid": OPENWEATHERMAP_API_KEY, "units": "metric"}
    try:
        response = requests.get(base_url, params=params)
        response.raise_for_status()
        data = response.json()
        # Convert the timestamp to local time string
        local_time = datetime.datetime.fromtimestamp(data["dt"]).strftime("%A, %B %d, %Y %H:%M:%S")
        result = {
            "location": data.get("name"),
            "temperature": data["main"]["temp"],
            "weather": data["weather"][0]["description"],
            "humidity": data["main"]["humidity"],
            "wind_speed": data["wind"]["speed"],
            "reported_at": local_time
        }
        return result
    except requests.exceptions.RequestException as e:
        return f"Error fetching current weather: {e}"

def get_forecast(city):
    """
    Fetches a 5-day weather forecast for the given city.
    Only future forecast entries (relative to current time) are returned.
    """
    base_url = "https://api.openweathermap.org/data/2.5/forecast"
    params = {"q": city, "appid": OPENWEATHERMAP_API_KEY, "units": "metric"}
    try:
        response = requests.get(base_url, params=params)
        response.raise_for_status()
        data = response.json()
        forecast_list = []
        now = datetime.datetime.now()
        for entry in data["list"]:
            # dt_txt is in the format "YYYY-MM-DD HH:MM:SS"
            dt = datetime.datetime.strptime(entry["dt_txt"], "%Y-%m-%d %H:%M:%S")
            if dt > now:  # Only include future times
                forecast_list.append({
                    "date_time": entry["dt_txt"],
                    "temperature": entry["main"]["temp"],
                    "weather": entry["weather"][0]["description"]
                })
        return forecast_list
    except requests.exceptions.RequestException as e:
        return f"Error fetching forecast: {e}"

# News function using NewsAPI
def get_current_news(topic=None):
    """
    Fetches a brief global news report using NewsAPI's "everything" endpoint.
    Returns the top 3 headlines (title and source) in a concise summary.
    If a topic is provided (and it's not "general"), it filters the news by that topic.
    """
    base_url = "https://newsapi.org/v2/everything"
    params = {
        "apiKey": NEWS_API_KEY,
        "language": "en",
        "sortBy": "publishedAt",
        "pageSize": 3  # Only the top 3 headlines for brevity
    }
    if topic and topic.lower() != "general":
        params["q"] = topic
    else:
        params["q"] = "news"

    try:
        response = requests.get(base_url, params=params)
        response.raise_for_status()
        data = response.json()
        articles = data.get("articles", [])
        if not articles:
            return "No news articles found."

        # Build a brief summary string
        summary_lines = ["Here are the latest global news headlines:"]
        for article in articles:
            title = article.get("title", "No title")
            source = article.get("source", {}).get("name", "Unknown source")
            summary_lines.append(f"- {title} ({source})")
        return "\n".join(summary_lines)
    except Exception as e:
        return f"Error fetching news: {e}"

# Movie Playback & Accurate Video Retrival
def play_local_movie(movie_name):
    """Tries to play a local movie file."""
    try:
        movie_path = movies.get(movie_name.lower())
        if movie_path:
            say(f"Playing {movie_name.title()} from your local library, Sir!")
            os.startfile(movie_path)  # Open the file using the default media player
        else:
            raise FileNotFoundError
    except FileNotFoundError:
        say(f"Sorry, {movie_name.title()} is not found in your local library.")
        open_amazon_prime_in_browser(movie_name)

def open_amazon_prime_in_browser(movie_name):
    """Opens Amazon Prime Video in a web browser if the app fails."""
    try:
        search_url = f"https://www.primevideo.com/search/ref=atv_sr_sug_{movie_name.replace(' ', '%20')}"
        os.system(f'start {search_url}')
        say(f"Opening Amazon Prime Video in your browser for {movie_name.title()}.")
    except Exception as e:
        say("Failed to open Amazon Prime in the browser.")
        print(f"Error: {e}")

def handle_movie_command(query):
    """Processes the voice command and directs to local or online movie search."""
    try:
        if "open the movie" in query.lower() or "open the video" in query.lower():
            movie_name = query.lower().replace("start the movie", "").replace("open the video", "").strip()
            if movie_name:
                play_local_movie(movie_name)
            else:
                say("Please specify the movie name, Sir!")
        else:
            say("I didn't understand the movie command.")
    except Exception as e:
        say("An unexpected error occurred while processing your request.")
        print(f"Error: {e}")


# Common directories to search
SEARCH_DIRECTORIES = [
    r"C:",
    r"D:",
    r"E:",
    r"F:\My Personal Backup",
    r"C:\Users\ASUS\Documents",
    r"C:\Users\ASUS\Downloads",
    r"F:\My Personal Backup\Local 'Disk D' Files",
    r"F:\My Personal Backup\Local 'Disk E' Files",
    r"E:\My Various Types Of Wallpapers",
    r"E:\My Spare Android Games Details And Special Game File",
    r"E:\My Programming File",
    r"E:\My Personal & University Work",
    r"E:\My Apps & Tools Downloads",
    r"E:\My Banking Details & IMP File",
    r"E:\My College Grp Songs, Solo Performances, Team Grp (2024 - Present)",
    r"E:\My German Studies & Requirements",
    r"D:\My Important Documents (2024 - Present)\My Personal Pics & Important Docs (2023 - present)",
    r"D:\New Movies & Web-Series (2024 - present)",
]

def find_file_or_folder(name, is_file=True):
    """Search for a file or folder by name in common directories."""
    try:
        matches = []
        for directory in SEARCH_DIRECTORIES:
            for root, dirs, files in os.walk(directory):
                items = files if is_file else dirs
                for item in items:
                    if name.lower() in item.lower():  # Case-insensitive search
                        matches.append(os.path.join(root, item))
        return matches
    except Exception as e:
        print(f"Error while searching: {e}")
        return []

def open_file_or_folder(query):
    """Handles opening files and folders by path or name."""
    try:
        pattern = r'open (file|folder)\s+["\']?(.+?)["\']?$'
        match = re.search(pattern, query, re.IGNORECASE)

        if match:
            open_type = match.group(1).lower()  # 'file' or 'folder'
            target = match.group(2).strip()

            # If the user provided a full path, open it directly
            if os.path.exists(target):
                os.startfile(target)
                print(f"Opening the {open_type} at {target}")
                return True

                # Otherwise, search for the file or folder by name
            matches = find_file_or_folder(target, is_file=(open_type == "file"))
            if matches:
                os.startfile(matches[0])  # Open the first match
                print(f"Opening {target} from {matches[0]}")
            else:
                print(f"Could not find {open_type} named {target}.")
            return True

        return False  # If the command didn't match
    except Exception as e:
        print(f"Error while opening {query}: {e}")
        return False


# New Feature: Download on Request
def download_file(url, category="general", destination=None):
    """Attempts to download a file if a direct link is available."""
    try:
        categories = {
            "apps": "Downloads/Apps",
            "music": "Downloads/Music",
            "videos": "Downloads/Videos",
            "documents": "Downloads/Documents",
            "general": "Downloads/General"
        }

        download_dir = categories.get(category, categories["general"])
        os.makedirs(download_dir, exist_ok=True)

        parsed_url = urllib.parse.urlparse(url)
        filename = os.path.basename(parsed_url.path) or "downloaded_file"
        destination = os.path.join(download_dir, filename) if not destination else destination

        response = requests.get(url, stream=True)
        response.raise_for_status()

        with open(destination, 'wb') as f:
            for chunk in response.iter_content(chunk_size=8192):
                f.write(chunk)

        say(f"Download complete. File saved to {destination}.")
    except Exception as e:
        say("Unable to download the file directly. Opening the download page instead.")
        webbrowser.open(url)

def get_best_download_link(search_query):
    """Finds a potential download link from search results."""
    search_url = f"https://www.google.com/search?q={search_query.replace(' ', '+')}+official+download"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"}
    response = requests.get(search_url, headers=headers)
    soup = BeautifulSoup(response.text, 'html.parser')

    for link in soup.find_all('a', href=True):
        url = link['href']
        if url.startswith("http") and any(ext in url for ext in [".apk", ".exe", ".zip", ".dmg"]):
            return url
    return None

def search_play_store_app(app_name):
    """Searches for an app on Google Play Store and opens the page."""
    search_url = f"https://play.google.com/store/search?q={app_name.replace(' ', '+')}"
    say(f"Searching for {app_name} on Google Play Store...")
    webbrowser.open(search_url)

def handle_download_command(query):
    """Parses and executes automatic/manual download commands."""
    query_lower = query.lower()
    url_match = re.search(r'https?://\S+', query)

    if "download" in query_lower:
        if url_match:
            url = url_match.group(0)
            category = "apps" if any(ext in query_lower for ext in ["apk", "exe", "software", "program"]) else "general"
            download_file(url, category)
        elif "from google store" in query_lower:
            app_name = query_lower.replace("download", "").replace("from google store", "").strip()
            search_play_store_app(app_name)
        else:
            search_query = query.replace("download", "").strip()
            best_link = get_best_download_link(search_query)
            if best_link:
                say(f"Opening download page for {search_query}...")
                webbrowser.open(best_link)
            else:
                say("No direct download link found. Opening search results instead.")
                webbrowser.open(f"https://www.google.com/search?q={search_query.replace(' ', '+')}+official+download")
        return True
    return False


#New Feature: Scanning Any File Type To Extract Detailed Information From It.
def scan_file(filepath):
    global scanned_file_content, last_action
    try:
        filepath = filepath.strip('"')  # Sanitize input path

        if not os.path.exists(filepath):
            say("The file does not exist. Please provide a valid file path.")
            return

        ext = os.path.splitext(filepath)[1].lower()

        if ext == ".txt":
            with open(filepath, 'r', encoding='utf-8') as f:
                scanned_file_content = f.read()

        elif ext == ".pdf":
            with open(filepath, 'rb') as f:
                reader = PyPDF2.PdfReader(f)
                text = ""
                for page in reader.pages:
                    text += page.extract_text() or ""
                scanned_file_content = text

        elif ext == ".docx":
            doc = Document(filepath)
            scanned_file_content = "\n".join([para.text for para in doc.paragraphs])

        elif ext in [".png", ".jpg", ".jpeg", ".bmp"]:
            image = Image.open(filepath)
            pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
            scanned_file_content = pytesseract.image_to_string(image)

        elif ext in [".xls", ".xlsx"]:
            workbook = openpyxl.load_workbook(filepath, data_only=True)
            text = ""
            for sheet in workbook.sheetnames:
                ws = workbook[sheet]
                for row in ws.iter_rows(values_only=True):
                    text += " ".join(str(cell) for cell in row if cell is not None) + "\n"
            scanned_file_content = text

        else:
            say("Unsupported file format. Please provide a TXT, PDF, DOCX, Excel, or image file.")
            return

        last_action = "file_scanned"
        say("File has been successfully scanned.")
        print(scanned_file_content[:])

    except Exception as e:
        say(f"Failed to scan file: {str(e)}")

# --- Follow-up Command Handling ---
def handle_followup_command(query):
    global scanned_file_content, last_action
    query = query.lower()

    if any(keyword in query for keyword in ["details", "about the file", "what's inside", "summarize", "tell me"]):
        if last_action == "file_scanned" and scanned_file_content:
            say("Here are the details from the last scanned file:")
            print(scanned_file_content[:])
        else:
            say("I don't have any scanned file content to talk about. Please scan a file first.")

    elif ("scan file" in query or "upload" in query):
        filepath = input("File Path: ").strip()
        say(f"File path received.")
        scan_file(filepath)

# --- Inside Your Scan File Main Loop ---
def scan_file_main_loop():
    global scanned_file_content, last_action
    extracted_text = None


if __name__ == '__main__':
    print('A.A.R.I.E.E.S')
    say("Hello Sir, I am ARVOS! How can I assist you Today?")

    # Ensure only the owner can interact
    if not recognize_owner():
        exit()

    # Load memory but no automatic announcement
    if memory:
        print("Memory loaded successfully.")

    applications = [
        ["Command Prompt", "cmd.exe"],
        ["Calculator", "calc.exe"],
        ["Discord", r"C:\Users\ASUS\AppData\Local\Discord\app-1.0.9192\Discord.exe"],
        ["Steam", r"C:\Program Files (x86)\Steam\steam.exe"],
        ["Epic Games Launcher", r"C:\Program Files (x86)\Epic Games\Launcher\Portal\Binaries\Win32\EpicGamesLauncher.exe"],
        ["Ubisoft Connect", r"C:\Program Files (x86)\Ubisoft\Ubisoft Game Launcher\UbisoftConnect.exe"],
        ["Windscribe", r"C:\Program Files\Windscribe\Windscribe.exe"],
        ["Opera Browser", r"C:\Users\ASUS\AppData\Local\Programs\Opera\opera.exe"],
        ["VS Code", r"C:\Users\ASUS\AppData\Local\Programs\Microsoft VS Code\Code.exe"],
        ["PyCharm Community", r"C:\Program Files\JetBrains\PyCharm Community Edition 2024.3.1.1\bin\pycharm64.exe"],
        ["uTorrent", r"C:\Users\ASUS\AppData\Roaming\utorrent\uTorrent.exe"],
        ["EA Sports", r"C:\Program Files\Electronic Arts\EA Desktop\EA Desktop\EALauncher.exe"],
        ["Zoom", r"C:\Users\ASUS\AppData\Roaming\Zoom\bin\Zoom.exe"],
        ["Chrome Browser", r"C:\Program Files\Google\Chrome\Application\chrome.exe"],
        ["P Games Beta", r"C:\Program Files\Google\Play Games\Bootstrapper.exe"],
        ["HW Monitor", r"C:\Program Files\CPUID\HWMonitor\HWMonitor.exe"],
        ["Logitech G Hub", r"C:\Program Files\LGHUB\system_tray\lghub_system_tray.exe"],
        ["Cosmic Byte Settings", r"C:\Program Files\Cosmic Byte 7.1 GAMING HEADSET\CPL\FaceLift_x64.exe"],
        ["Audacity", r"C:\Program Files\Audacity\Audacity.exe"],
        ["DA Vinci Resolve", r"C:\Program Files\Blackmagic Design\DaVinci Resolve\Resolve.exe"],
        ["JetBrains Toolbox", r"C:\Users\ASUS\AppData\Local\JetBrains\Toolbox\bin\jetbrains-toolbox.exe"],
        ["Microsoft Edge", r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"],
        ["Mod Organiser", r"E:\Modding\MO2\ModOrganizer.exe"],
        ["NVIDIA Application", r"C:\Program Files\NVIDIA Corporation\NVIDIA app\CEF\NVIDIA app.exe"],
        ["Contamination", r"E:\My Spare Android Games Details And Special Game File\Special Types Of GamezX\(TRANSLATED) [RJ292155] CONTAMINATION By GFF Translated by ??????\CONTAMINATION\Game.exe"],
        ["Apostles", r"E:\My Spare Android Games Details And Special Game File\Special Types Of GamezX\Apostle Rebellion\Game.exe"],
        ["Latex Dungeon", r"E:\My Spare Android Games Details And Special Game File\Special Types Of GamezX\latex-Dungeon-1.5.5\Game.exe"],
        ["GPU Z", r"C:\Program Files (x86)\GPU-Z\GPU-Z.exe"],
        ["VLC", r"C:\Program Files\VideoLAN\VLC\vlc.exe"],
    ]
    store_apps = {
        "photos": "Microsoft.Windows.Photos_8wekyb3d8bbwe!App",
        "notepad": "Microsoft.WindowsNotepad_8wekyb3d8bbwe!App",
        "instagram": "Facebook.InstagramBeta_8xx8rvfyw5nnt!App",
        "twitter": "9E2F88E3.TWITTER_wgeqdkkx372wm!App",
        "intel graphics": "AppUp.IntelGraphicsExperience_8j3eq9eme6ctt!App",
        "sticky notes": "Microsoft.MicrosoftStickyNotes_8wekyb3d8bbwe!App",
        "facebook": "FACEBOOK.317180B0BB486_8xx8rvfyw5nnt!App",
        "terminal": "Microsoft.WindowsTerminal_8wekyb3d8bbwe!App",
        "sound recorder": "Microsoft.WindowsSoundRecorder_8wekyb3d8bbwe!App",
        "armoury crate": "B9ECED6F.ArmouryCrate_qmba6cd70vzyy!App",
        "linkedin": "7EE7776C.LinkedInforWindows_w1wdnht996qgy!App",
        "alarms": "Microsoft.WindowsAlarms_8wekyb3d8bbwe!App",
        "camera": "Microsoft.WindowsCamera_8wekyb3d8bbwe!App",
        "aura creator": "B9ECED6F.AURACreator_qmba6cd70vzyy!App",
        "whatsapp": "5319275A.WhatsAppDesktop_cv1g1gvanyjgm!App",
        "paint": "Microsoft.Paint_8wekyb3d8bbwe!App",
        "clip champ": "Clipchamp.Clipchamp_yxz26nhyzhsrt!App",
        "prime video": "AmazonVideo.PrimeVideo_pwbj9vvecjh7j!App",
        "copilot": "Microsoft.Copilot_8wekyb3d8bbwe!App",
        "dolby access": "DolbyLaboratories.DolbyAccess_rz1tebttyb220!App",
        "get help": "Microsoft.GetHelp_8wekyb3d8bbwe!App",
        "windows maps": "Microsoft.WindowsMaps_8wekyb3d8bbwe!App",
        "quick assist": "MicrosoftCorporationII.QuickAssist_8wekyb3d8bbwe!App",
        "to do": "Microsoft.Todos_8wekyb3d8bbwe!App",
        "feedback hub": "Microsoft.WindowsFeedbackHub_8wekyb3d8bbwe!App",
        "solitaire": "Microsoft.MicrosoftSolitaireCollection_8wekyb3d8bbwe!App",
        "bing search": "Microsoft.BingSearch_8wekyb3d8bbwe!App",
        "asus glide x": "B9ECED6F.Glidex_qmba6cd70vzyy!App",
        "your phone": "Microsoft.YourPhone_8wekyb3d8bbwe!App",
        "my asus": "B9ECED6F.ASUSPCAssistant_qmba6cd70vzyy!App"
    }

    # Local movie library
    movies = {
        "a quiet place day 1": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\A Quiet Place Day One (2024)\A Quiet Place Day One (2024) [1080p] BluRay x264 [YTS].mp4",
        "alien": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Alien & Predator Series (1979 - 2022)\1. Alien (1979)\Alien (1979) [1080p] x264 BluRay [YTS].mp4",
        "aliens": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Alien & Predator Series (1979 - 2022)\2. Aliens (1986)\Aliens (1986) [1080p] x264 BluRay [YTS].mp4",
        "predator": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Alien & Predator Series (1979 - 2022)\3. Predator (1987)\Predator (1987) [1080p] x264 BluRay [YTS].mp4",
        "predator 2": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Alien & Predator Series (1979 - 2022)\4. Predator 2 (1990)\Predator 2 (1990) [1080p] x264 BluRay [YTS].mp4",
        "alien 3": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Alien & Predator Series (1979 - 2022)\5. Alien� DC (1992)\Alien� (1992) [1080p] BluRay x264 [YTS].mp4",
        "alien resurrection": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Alien & Predator Series (1979 - 2022)\6. Alien Resurrection (1997)\Alien Resurrection (1997) [1080p] x264 BluRay [YTS].mp4",
        "alien verses predator": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Alien & Predator Series (1979 - 2022)\7. Alien vs Predator (2004)\Alien Vs Predator (2004) [1080p] x264 BluRay [YTS].mp4",
        "alien verses predator requiem": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Alien & Predator Series (1979 - 2022)\8. Aliens Vs. Predator Requiem (2007)\Aliens Vs Predator Requiem (2007) [1080p] x264 BluRay [YTS].mp4",
        "predators": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Alien & Predator Series (1979 - 2022)\9. Predators (2010)\Predators (2010) [1080p] x264 BluRay [YTS].mp4",
        "prometheus": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Alien & Predator Series (1979 - 2022)\10. Prometheus (2012)\Prometheus (2012) [1080p] BluRay x264 [YTS].mp4",
        "alien covenant": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Alien & Predator Series (1979 - 2022)\11. Alien Covenant (2017)\Alien Covenant (2017) [1080p] x264 BluRay [YTS].mp4",
        "the predator": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Alien & Predator Series (1979 - 2022)\12. The Predator (2018)\The Predator (2018) [1080p] x264 BluRay [YTS].mp4",
        "prey": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Alien & Predator Series (1979 - 2022)\13. Prey (2022)\Prey (2022) [1080p] BluRay x265 [YTS].mp4",
        "alien romulus": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Alien & Predator Series (1979 - 2022)\14. Alien - Romulus (2024)\Alien - Romulus (2024) [1080p] BluRay x264 [YTS].mp4",
        "animal": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Animal (2023)\Animal (2023) [1080p] WEBRip x265 [10bit] [5.1] [YTS.MX].mp4",
        "annabelle": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Annebelle Series (2014 - 19)\1. Annabelle (2014)\Annabelle (2014) [1080p] x264 Blu-Ray [YTS].mp4",
        "annabelle creation": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Annebelle Series (2014 - 19)\2. Annabelle Creation (2017)\Annabelle Creation (2017) [1080p] x264 Blu-Ray [YTS].mp4",
        "annabelle comes home": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Annebelle Series (2014 - 19)\3. Annabelle Comes Home (2019)\Annabelle Comes Home (2019) [1080p] x264 Blu-Ray [YTS].mp4",
        "ant man": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Ant Man Series (2015 - 23)\1. Ant Man (2015)\Ant-Man (2015) [2160p] BluRay x265 [10bit] [4K] [YTS].mkv",
        "ant man and the wasp": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Ant Man Series (2015 - 23)\2. Ant Man And The Wasp (2018)\Ant Man And The Wasp (2018) [1080p] x264 Blu-Ray[YTS].mp4",
        "ant man and the wasp quantumania": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Ant Man Series (2015 - 23)\3. Ant-Man & The Wasp - Quantumania (2023)\Ant-Man & The Wasp - Quantumania (2023) [2160p] [4K] BluRay x265 [YTS].mkv",
        "arcane season 1 episode 1": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\ARCANE Series (2021 - 24)\1. ARCANE (2021) - Season 1 Episode 1 - Welcome to the Playground\Arcane.S01E01.Welcome.to.the.Playground.1080p.NF.WEB-DL.DDP5.1.HDR.HEVC-TEPES.mkv",
        "arcane season 1 episode 2": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\ARCANE Series (2021 - 24)\2. ARCANE (2021) - Season 1 Episode 2 - Some Mysteries Are Better Left Unsolved\ARCANE (2021) - S01E02 - Some Mysteries Are Better Left Unsolved [1080p] BluRay x264 [YTS].mkv",
        "arcane season 1 episode 3": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\ARCANE Series (2021 - 24)\3. ARCANE (2021) - Season 1 Episode 3 - The Base Violence Necessary For Change\ARCANE (2021) - S01E03 - The Base Violence Necessary For Change [1080p] BluRay x264 [YTS].mkv",
        "arcane season 1 episode 4": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\ARCANE Series (2021 - 24)\4. ARCANE (2021) - Season 1 Episode 4 - Happy Progress Day\ARCANE (2021) - S01E04 - Happy Progress Day [1080p] BluRay x264 [YTS].mkv",
        "arcane season 1 episode 5": r"F:F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\ARCANE Series (2021 - 24)\5. ARCANE (2021) - Season 1 Episode 5 - Every Body Wants To Be My Enemy\ARCANE (2021) - S01E05 - Every Body Wants To Be My Enemy [1080p] BluRay x264 [YTS].mkv",
        "arcane season 1 episode 6": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\ARCANE Series (2021 - 24)\6. ARCANE (2021) - Season 1 Episode 6 - When These Walls Come Trembling Down\ARCANE (2021) - S0106 - When These Walls Come Trembling Down [1080p] BluRay x264 [YTS].mkv",
        "arcane season 1 episode 7": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\ARCANE Series (2021 - 24)\7. ARCANE (2021)  - Season 1 Episode 7 - The Boy Savior\ARCANE (2021)  - Season 1 Episode 7 - The Boy Savior [1080p] BluRay x264 [YTS].mkv",
        "arcane season 1 episode 8": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\ARCANE Series (2021 - 24)\8. ARCANE (2021) - Season 1 Episode 8 - Oil And Water\ARCANE (2021) - S01E08 - Oil And Water [1080p] BluRay x264 [YTS].mkv",
        "arcane season 1 episode 9": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\ARCANE Series (2021 - 24)\9. ARCANE (2021) - Season 1 Episode 9 - The Monster You Created\ARCANE (2021) - Season 1 Episode 9 - The Monster You Created [1080p] BluRay x264 [YTS].mkv",
        "arcane season 2 episode 1": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\ARCANE Series (2021 - 24)\ARCANE (Season 2)\1. ARCANE (2024) - Season 2 Episode 1 - Heavy Is The Crown\ARCANE (2024) - S02E01 - Heavy Is The Crown [1080p] BluRay [YTS].mkv",
        "arcane season 2 episode 2": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\ARCANE Series (2021 - 24)\ARCANE (Season 2)\2. ARCANE (2024) - Season 2 Episode 2 - Watch It All Burn\ARCANE (2024) - S02E02 - Watch It All Burn [1080p] BluRay [YTS].mkv",
        "arcane season 2 episode 3": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\ARCANE Series (2021 - 24)\ARCANE (Season 2)\3. ARCANE (2024) - Season 2 Episode 3 - Finally Got The Name Right\ARCANE (2024) - S02E03 - Finally Got The Name Right [1080p] BluRay [YTS].mkv",
        "arcane season 2 episode 4": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\ARCANE Series (2021 - 24)\ARCANE (Season 2)\4. ARCANE (2024) - Season 2 Episode 4 - Paint The Town Blue\ARCANE (2024) - S02E04 - Paint The Town Blue [1080p] BluRay [YTS].mkv",
        "arcane season 2 episode 5": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\ARCANE Series (2021 - 24)\ARCANE (Season 2)\5. ARCANE (2024) - Season 2 Episode 5 - Blisters & Bedrocks\ARCANE (2024) - S02E05 - Blisters & Bedrocks [1080p] BluRay [YTS].mkv",
        "arcane season 2 episode 6": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\ARCANE Series (2021 - 24)\ARCANE (Season 2)\6. ARCANE (2024) - Season 2 Episode 6 - The Message Hidden Within The Pattern\ARCANE (2024) - S02E06 - The Message Hidden Within The Pattern [1080p] BluRay [YTS].mkv",
        "arcane season 2 episode 7": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\ARCANE Series (2021 - 24)\ARCANE (Season 2)\7. ARCANE (2024) - Season 2 Episode 7 - Pretend Like It's The First Time\ARCANE (2024) - S02E07 - Pretend Like It's The First Time [1080p] BluRay [YTS].mkv",
        "arcane season 2 episode 8": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\ARCANE Series (2021 - 24)\ARCANE (Season 2)\8. ARCANE (2024) - Season 2 Episode 8 - Killing Is A Cycle\ARCANE (2024) - S02E08 - Killing Is A Cycle [1080p] BluRay [YTS].mkv",
        "arcane season 2 episode 9": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\ARCANE Series (2021 - 24)\ARCANE (Season 2)\9. ARCANE (2024) - Season 2 Episode 9 - The Dirt Under Your Nails\ARCANE (2024) - S02E09 - The Dirt Under Your Nails [1080p] BluRay [YTS].mkv",
        "avatar": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Avatar Series (2009 - 2027)\1. Avatar (2009)\Avatar (2009) [1080p] x264 BluRay [YTS].mp4",
        "avatar the way of water": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Avatar Series (2009 - 2027)\2. Avatar - The Way Of Water (2022)\Avatar - The Way Of Water (2022) [2160p]-[4K] BluRay x265 [YTS].mkv",
        "avengers": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Avengers Series (2012 - 19)\1. The Avengers (2012)\The Avengers (2012) [2160p] x265 BluRay [4K] [YTS].mkv",
        "avengers age of ultron": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Avengers Series (2012 - 19)\2. Avengers - Age Of Ultron (2015)\Avengers - Age Of Ultron (2015) [1080p] x264 Blu-Ray [YTS].mp4",
        "avengers infinity war": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Avengers Series (2012 - 19)\3. Avengers - Infinity War (2018)\Avengers InfinityWar (2018) [1080p] x264 Blu-Ray [YTS].mp4",
        "avengers end game": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Avengers Series (2012 - 19)\4. Avengers - EndGame (2019)\Avengers -Endgame (2019) [1080p] x264 [Blu-Ray] [YTS].mp4",
        "bhool bhulaiyaa": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Bhool Bhulaiyaa (2007)\Bhool Bhulaiyaa (2007) [1080p] BluRay x264 [YTS].mp4",
        "black panther": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Black Panther Series (2018 - 22)\1. Black Panther (2018)\Black Panther (2018) [1080p] x264 Blu-Ray [YTS].mp4",
        "black panther wakanda forever": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Black Panther Series (2018 - 22)\2. Black Panther - Wakanda Forever (2022)\Black Panther - Wakanda Forever (2022) [1080p] BluRay x264 [YTS].mp4",
        "black widow": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Black Widow (2021)\Black Widow (2021) [1080p] x264 BluRay [YTS].mp4",
        "captain america the first avenger": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Captain America Series (2011 - 16)\1. Captain America - The First Avenger (2011)\Captain America - The First Avenger [1080p] x264 Blu-Ray [YTS].mp4",
        "captain america the winter soldier": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Captain America Series (2011 - 16)\2. Captain America - The Winter Soldier (2014)\Captain America - The Winter Soldier (2014) [1080p] x264 Blu-Ray [YTS].mp4",
        "captain america civil war": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Captain America Series (2011 - 16)\3. Captain America - Civil War (2016)\Captain America - Civil War (2016) [1080p] BluRay x264 [YTS].mp4",
        "code 8 part 2": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Code 8 - Part II (2024)\Code 8 - Part II (2024) [1080p] BluRay x265 [YTS].mp4",
        "the conjuring": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Conjuring Series (2013 - 18)\1. The Conjuring (2013)\The Conjuring (2013) [1080p] x264 Blu-Ray [YTS].mp4",
        "the conjuring 2": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Conjuring Series (2013 - 18)\2. The Conjuring 2 (2016)\The Conjuring 2 (2016) [1080p] x264 Blu-Ray [YTS].mp4",
        "the nun": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Conjuring Series (2013 - 18)\3. The Nun (2018)\The Nun (2018) [1080p] x264 BluRay [YTS].mp4",
        "the conjuring the devil made me do it": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Conjuring Series (2013 - 18)\4. The Conjuring - The Devil Made Me Do It (2021)\The Conjuring - The Devil Made Me Do It (2021) [1080p] x264 BluRay [YTS].mp4",
        "the nun 2": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Conjuring Series (2013 - 18)\5. The Nun II (2023)\The Nun II (2023) [1080p] x264 BluRay [YTS].mp4",
        "dark season 1 episode 1": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\DARK Series (2017 - 20)\DARK - Season 1 (2017)\1. DARK - S01E01 Secrets (2017)\DARK - S01E01 Secrets (2017) [1080p] x264 BluRay [YTS].mkv",
        "dark season 1 episode 2": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\DARK Series (2017 - 20)\DARK - Season 1 (2017)\2. DARK - S01E02 Lies (2017)\DARK - S01E02 Lies (2017) [1080p] x264 BluRay [YTS].mkv",
        "dark season 1 episode 3": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\DARK Series (2017 - 20)\DARK - Season 1 (2017)\3. DARK - S01E03 Past & Present  (2017)\DARK - S01E03 Past & Present  (2017) [1080p] x264 BluRay [YTS].mkv",
        "dark season 1 episode 4": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\DARK Series (2017 - 20)\DARK - Season 1 (2017)\4. DARK - S01E04 Double Lives  (2017)\DARK - S01E04 Double Lives  (2017) [1080p] x264 BluRay [YTS].mkv",
        "dark season 1 episode 5": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\DARK Series (2017 - 20)\DARK - Season 1 (2017)\5. DARK - S01E05 Truths (2017)\DARK - S01E05 Truths (2017) [1080p] x264 BluRay [YTS].mkv",
        "dark season 1 episode 6": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\DARK Series (2017 - 20)\DARK - Season 1 (2017)\6. DARK - S01E06 Sic Mundus Creatus Est (2017)\DARK - S01E06 Sic Mundus Creatus Est (2017) [1080p] x264 BluRay [YTS].mkv",
        "dark season 1 episode 7": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\DARK Series (2017 - 20)\DARK - Season 1 (2017)\7. DARK - S01E07 CrossRoads (2017)\DARK - S01E07 CrossRoads (2017) [1080p] x264 BluRay [YTS].mkv",
        "dark season 1 episode 8": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\DARK Series (2017 - 20)\DARK - Season 1 (2017)\8. DARK - S01E08 As You Sow, So You Shall Reap (2017)\DARK - S01E08 As You Sow, So You Shall Reap (2017) [1080p] x264 BluRay [YTS].mkv",
        "dark season 1 episode 9": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\DARK Series (2017 - 20)\DARK - Season 1 (2017)\9. DARK - S01E09 Everything Is Now (2017)\DARK - S01E09 Everything Is Now (2017) [1080p] x264 BluRay [YTS].mkv",
        "dark season 1 episode 10": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\DARK Series (2017 - 20)\DARK - Season 1 (2017)\10. DARK - S01E10 Alpha & Omega (2017)\DARK - S01E10 Alpha & Omega (2017) [1080p] x264 BluRay [YTS].mkv",
        "dark season 2 episode 1": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\DARK Series (2017 - 20)\DARK - Season 2 (2019)\1. DARK - S02E01 Beginnings & Endings (2019)\DARK - S02E01 Beginnings & Endings (2019) [1080p] x264 BluRay [YTS].mkv",
        "dark season 2 episode 2": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\DARK Series (2017 - 20)\DARK - Season 2 (2019)\2. DARK - S02E02 Dark Matter (2019)\DARK - S02E02 Dark Matter (2019) [1080p] x264 BluRay [YTS].mkv",
        "dark season 2 episode 3": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\DARK Series (2017 - 20)\DARK - Season 2 (2019)\3. DARK - S02E03 Ghosts (2019)\DARK - S02E03 Ghosts (2019) [1080p] x264 BluRay [YTS].mkv",
        "dark season 2 episode 4": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\DARK Series (2017 - 20)\DARK - Season 2 (2019)\4. DARK - S02E04 The Travelers (2019)\DARK - S02E04 The Travelers (2019) [1080p] x264 BluRay [YTS].mkv",
        "dark season 2 episode 5": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\DARK Series (2017 - 20)\DARK - Season 2 (2019)\5. DARK - S02E05 Lost & Found (2019)\DARK - S02E05 Lost & Found (2019) [1080p] x264 BluRay [YTS].mkv",
        "dark season 2 episode 6": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\DARK Series (2017 - 20)\DARK - Season 2 (2019)\6. DARK - S02E06 An Endless Cycles (2019)\DARK - S02E06 An Endless Cycles (2019) [1080p] x264 BluRay [YTS].mkv",
        "dark season 2 episode 7": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\DARK Series (2017 - 20)\DARK - Season 2 (2019)\7. DARK - S02E07 The White Devil (2019)\DARK - S02E07 The White Devil (2019) [1080p] x264 BluRay [YTS].mkv",
        "dark season 2 episode 8": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\DARK Series (2017 - 20)\DARK - Season 2 (2019)\8. DARK - S02E08 Endings & Beginnings (2019)\DARK - S02E08 Endings & Beginnings (2019) [1080p] x264 BluRay [YTS].mkv",
        "dark season 3 episode 1": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\DARK Series (2017 - 20)\DARK - Season 3 (2020)\1. DARK - S03E01 Deja-vu (2020)\DARK - S03E01 Deja-vu (2020) [1080p] x264 BluRay [YTS].mkv",
        "dark season 3 episode 2": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\DARK Series (2017 - 20)\DARK - Season 3 (2020)\2. DARK - S03E02 The Survivors (2020)\DARK - S03E02 The Survivors (2020) [1080p] x264 BluRay [YTS].mkv",
        "dark season 3 episode 3": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\DARK Series (2017 - 20)\DARK - Season 3 (2020)\3. DARK - S03E03 Adam & Eva (2020)\DARK - S03E03 Adam & Eva (2020) [1080p] x264 BluRay [YTS].mkv",
        "dark season 3 episode 4": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\DARK Series (2017 - 20)\DARK - Season 3 (2020)\4. DARK - S03E04 The Origin (2020)\DARK - S03E04 The Origin (2020) [1080p] x264 BluRay [YTS].mkv",
        "dark season 3 episode 5": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\DARK Series (2017 - 20)\DARK - Season 3 (2020)\5. DARK - S03E05 Life & Death (2020)\DARK - S03E05 Life & Death (2020) [1080p] x264 BluRay [YTS].mkv",
        "dark season 3 episode 6": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\DARK Series (2017 - 20)\DARK - Season 3 (2020)\6. DARK - S03E06 Light & Shadow (2020)\DARK - S03E06 Light & Shadow (2020) [1080p] x264 BluRay [YTS].mkv",
        "dark season 3 episode 7": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\DARK Series (2017 - 20)\DARK - Season 3 (2020)\7. DARK - S03E07 Between The Time (2020)\DARK - S03E07 Between The Time (2020) [1080p] x264 BluRay [YTS].mkv",
        "dark season 3 episode 8": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\DARK Series (2017 - 20)\DARK - Season 3 (2020)\8. DARK - S03E08 Paradise (2020)\DARK - S03E08 Paradise (2020) [1080p] x264 BluRay [YTS].mkv",
        "deadpool": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\DeadPool Series (2016 - 18)\DeadPool (2016)\Deadpool (2016) [720p] x264 Blu-Ray [Dual-Audio].mkv",
        "deadpool 2": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\DeadPool Series (2016 - 18)\DeadPool 2 (2018)\Deadpool 2 (2018) [1080p] x264 Blu-Ray [Dual Audio].mkv",
        "doctor strange": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Doctor Strange Series (2016 - 22)\1. Doctor Strange (2016)\Doctor Strange (2016) [1080p] x264 Blu-Ray [YTS].mp4",
        "doctor strange in the multiverse of madness": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Doctor Strange Series (2016 - 22)\2. Doctor Strange - In The Multiverse Of Madness (2022)\Doctor Strange - In The Multiverse Of Madness (2022) [2160p] x265 BluRay [4K] [YTS].mkv",
        "dune part 1": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Dune Series (2021 - 24)\1. Dune (2021)\Dune (2021) [2160p] x265 BluRay [4K] [YTS].mkv",
        "dune part 2": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Dune Series (2021 - 24)\2. Dune - Part Two (2024)\Dune - Part Two (2024) [1080p] BluRay x265 [YTS].mp4",
        "eternals": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Eternals (2021)\Eternals (2021) [1080p] x264 BluRay [YTS].mp4",
        "the falcon and the winter soldier season 1 episode 1": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Falcon And The Winter Soldier (2021)\The Falcon And The Winter Soldier S01E01 - New World Order (2021) [1080p] x264 BluRay [YTS].mkv",
        "the falcon and the winter soldier season 1 episode 2": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Falcon And The Winter Soldier (2021)\The Falcon And The Winter Soldier S01E02 - The Star-Strangled Man (2021) [1080p] x264 BluRay [YTS].mkv",
        "the falcon and the winter soldier season 1 episode 3": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Falcon And The Winter Soldier (2021)\The Falcon And The Winter Soldier S01E03 - Power Broker (2021) [1080p] x264 BluRay [YTS].mkv",
        "the falcon and the winter soldier season 1 episode 4": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Falcon And The Winter Soldier (2021)\The Falcon And The Winter Soldier S01E04 - The World Is Watching (2021) [1080p] x264 BluRay [YTS].mkv",
        "the falcon and the winter soldier season 1 episode 5": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Falcon And The Winter Soldier (2021)\The Falcon And The Winter Soldier S01E05 - Truth  (2021) [1080p] x264 BluRay [YTS].mkv",
        "the falcon and the winter soldier season 1 episode 6": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Falcon And The Winter Soldier (2021)\The Falcon And The Winter Soldier S01E06 - One World, One People (2021) [1080p] x264 BluRay [YTS].mkv",
        "the fast and the furious": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Fast and The Furious Series (2001 - 21)\1. The Fast & The Furious (2001)\The Fast And The Furious (2001) [1080p] x264 Blu-Ray [YTS].mp4",
        "2 fast 2 furious": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Fast and The Furious Series (2001 - 21)\2. 2 Fast 2 Furious (2003)\2 Fast 2 Furious (2003) [1080p] x264 Blu-Ray [YTS].mp4",
        "fast and furious tokyo drift": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Fast and The Furious Series (2001 - 21)\3. Fast & Furious - Tokyo Drift (2006)\The Fast And The Furious -Tokyo Drift (2006) [1080p] x264 Blu-Ray [YTS].mp4",
        "fast and furious": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Fast and The Furious Series (2001 - 21)\4. Fast and Furious (2009)\Fast and Furious (2009) [1080p] x264 Blu-Ray [YTS].mp4",
        "fast 5": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Fast and The Furious Series (2001 - 21)\5. Fast Five (2011)\Fast Five (2011) [1080p] x264 Blu-Ray [YTS].mp4",
        "furious 6": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Fast and The Furious Series (2001 - 21)\6. Furious 6 (2013)\Furious 6 (2013) [1080p] x264 Blu-ray [YTS].mp4",
        "furious 7": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Fast and The Furious Series (2001 - 21)\7. Furious 7 (2015)\Furious Seven (2015) [1080p] x264 [Blu-Ray][YIFY].mp4",
        "the fate of the furious": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Fast and The Furious Series (2001 - 21)\8. The Fate Of The Furious (2017)\The Fate Of The Furious (2017) [1080p] x264 [Blu-Ray].mp4",
        "fast and furious presents hobbs and shaw": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Fast and The Furious Series (2001 - 21)\9. Fast and Furious Presents - Hobbs and Shaw (2019)\Fast & Furious Presents -Hobbs & Shaw (2019) [1080p] x264 Blu-Ray [YTS].mp4",
        "f9": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Fast and The Furious Series (2001 - 21)\10. F9 (2021)\F9 (2021) [1080p] x264 BluRay [YTS].mp4",
        "fast 10": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Fast and The Furious Series (2001 - 21)\11. Fast X (2023)\Fast X (2023) [1080p] BluRay x265 [YTS].mp4",
        "g.i. joe rise of the cobra": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\G.I. Joe Origins Series (2009 - 21)\1. G.I. Joe - Rise Of The Cobra (2009)\G.I. Joe - Rise Of The Cobra (2009) [1080p] x264 BluRay [YTS].mp4",
        "g.i. joe retaliation": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\G.I. Joe Origins Series (2009 - 21)\2. G.I. Joe - Retaliation (2013)\G.I. Joe - Retaliation (2013) [1080p] x264 BluRay [YTS].mp4",
        "snake eyes": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\G.I. Joe Origins Series (2009 - 21)\Snake Eyes (2021)\Snake Eyes (2021) [2160p] x265 BluRay [4K] [YTS].mkv",
        "ghost rider": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Ghost Rider Series (2007 - 11)\1. Ghost Rider (2007)\Ghost Rider (2007) [1080p] x264 Blu-Ray [YTS] [Dual  Audio].mp4",
        "ghost rider spirit of vengeance": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Ghost Rider Series (2007 - 11)\2. Ghost Rider - Spirit Of Vengeance (2011)\Ghost Rider - Spirit Of Vengeance (2011) [1080p] x264 Blu-ray[YIFY] [Dual Audio].mp4",
        "guardian of the galaxy volume 1": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Guardian Of The Galaxy Series (2014 - 23)\1. Guardians Of The Galaxy Vol.1 (2014)\Guardians Of The Galaxy (2014) 1080p x264 BluRay [YIFY].mp4",
        "guardian of the galaxy volume 2": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Guardian Of The Galaxy Series (2014 - 23)\2. Guardians Of The Galaxy Vol.2 (2017)\Guardians Of The Galaxy Vol.2 (2017) 1080p x264 [Dual Audio] Blu-Ray [YTS.AG].mp4",
        "guardian of the galaxy volume 3": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Guardian Of The Galaxy Series (2014 - 23)\3. Guardians Of The Galaxy Vol. 3 (2023)\Guardians Of The Galaxy - Vol.3 (2023) [2160p] [4K] BluRay x265 [YTS].mkv",
        "harry potter and the sorcerer's stone": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Harry Potter Series (2001 -11)\1. Harry Potter And The Sorcerer's Stone (2001)\Harry Potter and the Sorcerer's Stone (2001) [1080p] x264 BluRay [YTS].mp4",
        "harry potter and the chamber of secrets": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Harry Potter Series (2001 -11)\2. Harry Potter And The Chamber Of Secrets (2002)\Harry Potter and the Chamber of Secrets (2002) [1080p] x264 BluRay [YTS].mp4",
        "harry potter and the prisoner of azkaban": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Harry Potter Series (2001 -11)\3. Harry Potter And The Prisoner Of Azkaban (2004)\Harry Potter and the Prisoner of Azkaban (2004) [1080p] x264 BluRay [YTS].mp4",
        "harry potter and the goblet of fire": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Harry Potter Series (2001 -11)\4. Harry Potter And The Goblet Of Fire (2005)\Harry Potter and the Goblet of Fire (2005) [1080p] x264 BluRay [YTS].mp4",
        "harry potter and the order of phoenix": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Harry Potter Series (2001 -11)\5. Harry Potter And The Order Of The Phoenix (2007)\Harry Potter and the Order of the Phoenix (2007) [1080p] x264 BluRay [YTS].mp4",
        "harry potter and the half blood prince": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Harry Potter Series (2001 -11)\6. Harry Potter And The Half Blood Prince (2009)\Harry Potter and the Half-Blood Prince (2009) [1080p] x264 BluRay [YTS].mp4",
        "harry potter and the deathly hollows part 1": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Harry Potter Series (2001 -11)\7. Harry Potter And The Deathly Hollows - Part 1 (2010)\Harry Potter and the Deathly Hallows - Part 1 (2010) [1080p] x264 BluRay [YTS].mp4",
        "harry potter and the deathly hollows part 2": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Harry Potter Series (2001 -11)\8. Harry Potter And The Deathly Hollows - Part 2 (2011)\Harry Potter and the Deathly Hallows - Part 2 (2011) [1080p] x264 BluRay [YTS].mp4",
        "hawkeye season 1 episode 1": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Hawkeye Series (2021)\1. Hawkeye (2021) S01E01 - Never Meet Your Heroes\Hawkeye (2021) S01E01 - Never Meet Your Heroes [1080p] x264 BluRay [YTS].mkv",
        "hawkeye season 1 episode 2": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Hawkeye Series (2021)\2. Hawkeye (2021) S01E02 - Hide & Seek\Hawkeye (2021) S01E02 - Hide & Seek [1080p] x264 BluRay [YTS].mkv",
        "hawkeye season 1 episode 3": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Hawkeye Series (2021)\3. Hawkeye (2021) S01E03 - Echoes\Hawkeye (2021) S01E03 - Echoes [1080p] x264 BluRay [YTS].mkv",
        "hawkeye season 1 episode 4": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Hawkeye Series (2021)\4. Hawkeye (2021) S01E04 - Partners, Am I Right !\Hawkeye (2021) S01E04 - Partners, Am I Right ! [1080p] x264 BluRay [YTS].mkv",
        "hawkeye season 1 episode 5": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Hawkeye Series (2021)\5. Hawkeye (2021) S01E05 - Ronin\Hawkeye (2021) S01E05 - Ronin [1080p] x264 BluRay [YTS].mkv",
        "hawkeye season 1 episode 6": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Hawkeye Series (2021)\6. Hawkeye (2021) S01E06 - So This Is Christmas\Hawkeye (2021) S01E06 - So This Is Christmas [1080p] x264 BluRay [YTS].mkv",
        "heavenly delusion season 1 episode 1": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Heavenly Delusion - Anime Web Series (2023)\Tengoku_Daimakyou_-_01_[480p]_[Sub]_@Anime_Maniaa.mkv",
        "heavenly delusion season 1 episode 2": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Heavenly Delusion - Anime Web Series (2023)\Tengoku_Daimakyou_-_02_[480p]_[Sub]_@Anime_Maniaa.mkv",
        "heavenly delusion season 1 episode 3": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Heavenly Delusion - Anime Web Series (2023)\Tengoku_Daimakyou_-_03_[480p]_[Sub]_@Anime_Maniaac.mkv",
        "heavenly delusion season 1 episode 4": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Heavenly Delusion - Anime Web Series (2023)\Tengoku_Daimakyou_-_04_[480p]_[Sub]_@Anime_Maniaa.mkv",
        "heavenly delusion season 1 episode 5": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Heavenly Delusion - Anime Web Series (2023)\Tengoku_Daimakyou_-_05_[480p]_[Sub]_@Anime_Maniaa.mkv",
        "heavenly delusion season 1 episode 6": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Heavenly Delusion - Anime Web Series (2023)\Tengoku_Daimakyou_-_06_[480p]_[Sub]_@Anime_Maniaa.mkv",
        "heavenly delusion season 1 episode 7": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Heavenly Delusion - Anime Web Series (2023)\Tengoku_Daimakyou_-_07_[480p]_[Sub]_@Anime_Maniaa.mkv",
        "heavenly delusion season 1 episode 8": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Heavenly Delusion - Anime Web Series (2023)\Tengoku_Daimakyou_-_08_[480p]_[Sub]_@Anime_Maniaa.mkv",
        "heavenly delusion season 1 episode 9": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Heavenly Delusion - Anime Web Series (2023)\Tengoku_Daimakyou_-_09_[480p]_[Sub]_@Anime_Maniaa.mkv",
        "heavenly delusion season 1 episode 10": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Heavenly Delusion - Anime Web Series (2023)\Tengoku_Daimakyou_-_10_[480p]_[Sub]_@Anime_Maniaa.mkv",
        "heavenly delusion season 1 episode 11": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Heavenly Delusion - Anime Web Series (2023)\Tengoku_Daimakyou_-_11_[480p]_[Sub]_@Anime_Maniaa.mkv",
        "heavenly delusion season 1 episode 12": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Heavenly Delusion - Anime Web Series (2023)\Tengoku_Daimakyou_-_12_[480p]_[Sub]_@Anime_Maniaa.mkv",
        "heavenly delusion season 1 episode 13": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Heavenly Delusion - Anime Web Series (2023)\Tengoku_Daimakyou_-_13_[480p]_[Sub]_@Anime_Maniaa.mkv",
        "insidious": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Insidious Series (2010 - 18)\1. Insidious (2010)\Insidious (2010) [1080p] x264 BluRay [YTS].mp4",
        "insidious chapter 2": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Insidious Series (2010 - 18)\2. Insidious Chapter 2 (2013)\Insidious Chapter 2 (2013) [1080p] x264 BluRay [YTS].mp4",
        "insidious chapter 3": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Insidious Series (2010 - 18)\3. Insidious Chapter 3 (2015)\Insidious Chapter 3 (2015) [1080p] x264 BluRay [YTS].mp4",
        "insidious the last key": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Insidious Series (2010 - 18)\4. Insidious The Last Key (2018)\Insidious - The Last Key (2018) [1080p] x264 BluRay [YTS].mp4",
        "iron man": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Iron Man Series (2008 - 13)\1. Iron Man (2008)\Iron Man (2008)[1080p] x264 Blu-ray [YIFY] [Dual Audio].mp4",
        "iron man 2": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Iron Man Series (2008 - 13)\2. Iron Man 2 (2010)\Iron Man 2 (2010)[1080p] x264 Blu-ray[Dual Audio][YIFY].mp4",
        "iron man 3": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Iron Man Series (2008 - 13)\3. Iron Man 3 (2013)\Iron Man 3 (2013)[1080p] x264 Blu-ray [YIFY].mp4",
        "it": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\It Series (2017 - 19)\1. It (2017)\It (2017) [1080p] x264 BluRay [YTS].mp4",
        "it chapter 2": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\It Series (2017 - 19)\2. It Chapter 2 (2019)\It - Chapter 2 (2019) [1080p] x264 BluRay [YTS].mp4",
        "kesari": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Kesari (2019)\Kesari (2019) [1080p]  x264 BluRay [YTS].mp4",
        "kung fu panda 4": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Kung Fu Panda 4 (2024)\Kung Fu Panda 4 (2024) [1080p] BluRay x264 [YTS].mp4",
        "loki season 1 episode 1": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Loki Series (2021 - 23)\1. Loki Season 1 (2021)\1. Loki (2021) S01E01 - Glorious Purpose\Loki (2021) S01E01 - Glorious Purpose [1080p] x264 BluRay [YTS].mkv",
        "loki season 1 episode 2": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Loki Series (2021 - 23)\1. Loki Season 1 (2021)\2. Loki (2021) S01E02 - The Varient\Loki (2021) S01E02 - The Varient [1080p] x264 BluRay [YTS].mkv",
        "loki season 1 episode 3": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Loki Series (2021 - 23)\1. Loki Season 1 (2021)\3. Loki (2021) S01E03 - Lamentis\Loki (2021) S01E03 - Lamentis [1080p] x264 BluRay [YTS].mkv",
        "loki season 1 episode 4": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Loki Series (2021 - 23)\1. Loki Season 1 (2021)\4. Loki (2021) S01E04 - The Nexus Event\Loki (2021) S01E04 - The Nexus Event [1080p] x264 BluRay [YTS].mkv",
        "loki season 1 episode 5": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Loki Series (2021 - 23)\1. Loki Season 1 (2021)\5. Loki (2021) S01E05 - Journey Into Mystery\Loki (2021) S01E05 - Journey Into Mystery [1080p] x264 BluRay [YTS].mkv",
        "loki season 1 episode 6": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Loki Series (2021 - 23)\1. Loki Season 1 (2021)\6. Loki (2021) S01E06 - For All Time. Always\Loki (2021) S01E06 - For All Time. Always [1080p] x264 BluRay [YTS].mkv",
        "loki season 2 episode 1": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Loki Series (2021 - 23)\2. Loki Season 2 (2023)\Loki (2023) S02E01 - Ouroboros [1080p] x264 BluRay [YTS].mkv",
        "loki season 2 episode 2": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Loki Series (2021 - 23)\2. Loki Season 2 (2023)\Loki (2023) S02E02 - Breaking Brad [1080p] x264 BluRay [YTS].mkv",
        "loki season 2 episode 3": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Loki Series (2021 - 23)\2. Loki Season 2 (2023)\Loki (2023) S02E03 -1893 [1080p] x264 BluRay [YTS].mkv",
        "loki season 2 episode 4": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Loki Series (2021 - 23)\2. Loki Season 2 (2023)\Loki (2023) S02E04 - Heart of The TVA [1080p] x264 BluRay [YTS].mkv",
        "loki season 2 episode 5": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Loki Series (2021 - 23)\2. Loki Season 2 (2023)\Loki (2023) S02E05 - Science or Fiction [1080p] x264 BluRay [YTS].mkv",
        "loki season 2 episode 6": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Loki Series (2021 - 23)\2. Loki Season 2 (2023)\Loki (2023) S02E06 - Glorious Purpose [1080p] x264 BluRay [YTS].mkv",
        "madame web": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Madame Web (2024)\Madame Web (2024) [1080p] BluRay x265 [YTS].mp4",
        "mad max fury road": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Mad-Max Series (2015 - 24)\1. Mad Max - Fury Road (2015)\Mad Max - Fury Road (2015) [1080p] BluRay x265 [YTS].mp4",
        "furiosa a mad max saga": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Mad-Max Series (2015 - 24)\2. Furiosa - A Mad Max Saga (2024)\Furiosa - A Mad Max Saga (2024) [1080p] BluRay x265 [YTS].mp4",
        "malignant": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Malignant (2021)\Malignant (2021) [2160p] x265 BluRay [4K] [YTS].mkv",
        "captain marvel": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Mar - Vell Series (2019 - 2023)\1. Captain Marvel (2019)\Captain Marvel (2019) [1080p] x264 [Blu-Ray] [YTS].mp4",
        "the marvels": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Mar - Vell Series (2019 - 2023)\2. The Marvels (2023)\The Marvels (2023) [2160p] [4K] BluRay x265 [10bit] [YTS].mkv",
        "moon knight season 1 episode 1": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Moon Knight Series (2022)\1. Moon Knight (2022) S01E01 - The Goldfish Problem\Moon Knight (2022) S01E01 - The Goldfish Problem [1080p] x264 BluRay [YTS].mkv",
        "moon knight season 1 episode 2": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Moon Knight Series (2022)\2. Moon Knight (2022) S01E02 - Summon The Suit\Moon Knight (2022) S01E02 - Summon The Suit [1080p] x264 BluRay [YTS].mkv",
        "moon knight season 1 episode 3": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Moon Knight Series (2022)\3. Moon Knight (2022) S01E03 - The Friendly Type\Moon Knight (2022) S01E03 - The Friendly Type [1080p] x264 BluRay [YTS].mkv",
        "moon knight season 1 episode 4": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Moon Knight Series (2022)\4. Moon Knight (2022) S01E04 - The Tomb\Moon Knight (2022) S01E04 - The Tomb [1080p] x264 BluRay [YTS].mkv",
        "moon knight season 1 episode 5": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Moon Knight Series (2022)\5. Moon Knight (2022) S01E05 - Asylum\Moon Knight (2022) S01E05 - Asylum [1080p] x264 BluRay [YTS].mkv",
        "moon knight season 1 episode 6": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Moon Knight Series (2022)\6. Moon Knight (2022) S01E06 - Gods & Monsters\Moon Knight (2022) S01E06 - Gods & Monsters [1080p] x264 BluRay [YTS].mkv",
        "morbius": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Morbius (2022)\Morbius (2022) [1080p] x264 BluRay [YTS].mkv",
        "mortal combat": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Mortal Kombat (2021)\Mortal Kombat (2021) [1080p] x264 BluRay [YTS].mp4",
        "miss marvel season 1 episode 1": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Ms. Marvel (2022)\1. Ms. Marvel (2022) Season 1 Episode 1 - Generation Why\Ms. Marvel (2022) S01E01 - Generation Why [1080p] BluRay x264 [YTS].mkv",
        "miss marvel season 1 episode 2": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Ms. Marvel (2022)\2. Ms. Marvel (2022) Season 1 Episode 2 - Crushed\Ms. Marvel (2022) S01E02 - Crushed [1080p] BluRay x264 [YTS].mkv",
        "miss marvel season 1 episode 3": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Ms. Marvel (2022)\3. Ms. Marvel (2022) Season 1 Episode 3 - Destined\Ms. Marvel (2022) S01E03 - Destined [1080p] BluRay x264 [YTS].mkv",
        "miss marvel season 1 episode 4": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Ms. Marvel (2022)\4. Ms. Marvel (2022) Season 1 Episode 4 - Seeing Red\Ms.Marvel.S01E04.1080p.WEB.h264-KOGi.mkv",
        "miss marvel season 1 episode 5": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Ms. Marvel (2022)\5. Ms. Marvel (2022) Season 1 Episode 5 - Time & Again\Ms. Marvel (2022) S01E05 - Time & Again [1080p] BluRay x264 [YTS].mkv",
        "miss marvel season 1 episode 6": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Ms. Marvel (2022)\6. Ms. Marvel (2022) Season 1 Episode 6 - No Normal\Ms. Marvel (2022) S01E06 - No Normal [1080p] BluRay x264 [YTS].mkv",
        "pacific rim": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Pacific Rim Series (2013 - 18)\1. Pacific Rim (2013)\Pacific Rim (2013) [1080p] x264 BluRay [YTS].mp4",
        "pacific rim uprising": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Pacific Rim Series (2013 - 18)\2. Pacific Rim Uprising (2018)\Pacific Rim Uprising (2018) [1080p] x264 [YTS].mp4",
        "resident evil welcome to raccoon city": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Resident Evil - Welcome To Raccoon City (2021)\Resident Evil - Welcome To Raccoon City (2021) [1080p] x264 BluRay [YTS].mp4",
        "resident evil": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Resident Evil Series (2002 - 16)\1. Resident Evil (2002)\Resident Evil (2002) [1080p] x264 BluRay [YTS].mp4",
        "resident evil apocalypse": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Resident Evil Series (2002 - 16)\2. Resident Evil - Apocalypse (2004)\Resident Evil - Apocalypse (2004) [1080p] x264 BluRay [YTS].mp4",
        "resident evil extinction": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Resident Evil Series (2002 - 16)\3. Resident Evil - Extinction (2007)\Resident Evil - Extinction (2007) [1080p] x264 BluRay [YTS].mp4",
        "resident evil afterlife": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Resident Evil Series (2002 - 16)\4. Resident Evil - Afterlife (2010)\Resident Evil - AfterLife (2010) [1080p] x264 BluRay [YTS].mp4",
        "resident evil retribution": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Resident Evil Series (2002 - 16)\5. Resident Evil - Retribution (2012)\Resident Evil - Retribution (2012) [1080p] x264 BluRay [YTS].mp4",
        "resident evil the final chapter": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Resident Evil Series (2002 - 16)\6. Resident Evil - The Final Chapter (2016)\Resident Evil - The Final Chapter (2016) [1080p] x264 BluRay [YTS].mp4",
        "san andreas": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\San Andreas (2015)\San Andreas (2015) [2160p] BluRay x265 [4K] [YTS].mkv",
        "saw": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Saw Series (2001 - 23)\1. SAW I (2004)\Saw I (2004) [1080p] BluRay x264 [YTS].mp4",
        "saw 2": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Saw Series (2001 - 23)\2. SAW II (2005)\Saw II (2005) [1080p] BluRay x264 [YTS].mp4",
        "saw 3": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Saw Series (2001 - 23)\3. SAW III (2006)\Saw III (2006) [1080p] BluRay x264 [YTS].mp4",
        "saw 4": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Saw Series (2001 - 23)\4. SAW IV (2007)\Saw IV (2007) [1080p] BluRay x264 [YTS].mp4",
        "saw 5": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Saw Series (2001 - 23)\5. SAW V (2008)\Saw V (2008) [1080p] BluRay x264 [YTS].mp4",
        "saw 6": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Saw Series (2001 - 23)\6. SAW VI (2009)\Saw VI (2009) [1080p] BluRay x264 [YTS].mp4",
        "saw 7 the final chapter": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Saw Series (2001 - 23)\7. SAW VII - The Final Chapter (2010)\Saw VII The Final Chapter (2010) [1080p] BluRay x264 [YTS].mp4",
        "jigsaw": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Saw Series (2001 - 23)\8. Jigsaw (2017)\Jigsaw (2017) [1080p] x264 BluRay [YTS].mp4",
        "spiral": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Saw Series (2001 - 23)\9. Spiral (2021)\Spiral (2021) [1080p] BluRay x264 [YTS].mp4",
        "saw 10": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Saw Series (2001 - 23)\10. Saw X (2023)\Saw X (2023) [1080p] BluRay x265 [YTS].mp4",
        "scream": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Scream Series (2022 - 2023)\1. Scream (2022)\Scream (2022) [1080p] x264 BluRay [YTS].mp4",
        "scream 6": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Scream Series (2022 - 2023)\2. Scream VI (2023)\Scream VI (2023) [2160p] BluRay x265 [4K] [YTS].mkv",
        "secret invasion season 1 episode 1": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Secret Invasion (2023)\1. Secret Invasion (2023) Season 1 Episode 1 - Resurrection\Secret Invasion (2023) S01E01 - Resurrection [1080p] BluRay x264 [YTS].mkv",
        "secret invasion season 1 episode 2": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Secret Invasion (2023)\2. Secret Invasion (2023) Season 1 Episode 2 - Promises\Secret Invasion (2023) S01E02 - Promises [1080p] BluRay x264 [YTS].mkv",
        "secret invasion season 1 episode 3": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Secret Invasion (2023)\3. Secret Invasion (2023) Season 1 Episode 3 - Betrayed\Secret Invasion (2023) S01E03 - Betrayed [1080p] BluRay x264 [YTS].mkv",
        "secret invasion season 1 episode 4": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Secret Invasion (2023)\4. Secret Invasion (2023) Season 1 Episode 4 - Beloved\Secret Invasion (2023) S01E04 - Beloved [1080p] BluRay x264 [YTS].mkv",
        "secret invasion season 1 episode 5": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Secret Invasion (2023)\5. Secret Invasion (2023) Season 1 Episode 5 - Harvest\Secret Invasion (2023) S01E05 - Harvest [1080p] BluRay x264 [YTS].mkv",
        "secret invasion season 1 episode 6": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Secret Invasion (2023)\6. Secret Invasion (2023) Season 1 Episode 6 - Home\Secret Invasion (2023) S01E06 - Home [1080p] BluRay x264 [YTS].mkv",
        "shang chi and the legend of the ten rings": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Shang-Chi And The Legend Of The Ten Rings (2021)\Shang - Chi And The Legend Of The Ten Rings (2021) [2160p] x265 BluRay [4K] [YTS].mkv",
        "she hulk attorney at law season 1 episode 1": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\She-Hulk (2022)\1. She-Hulk - Attorney at Law (2022) Season 1 Episode 1 - A Normal Amount Of Rage\She-Hulk - Attorney at Law (2022) S01E01 - A Normal Amount of Rage [1080p] BluRay x264 [YTS].mkv",
        "she hulk attorney at law season 1 episode 2": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\She-Hulk (2022)\2. She-Hulk - Attorney at Law (2022) Season 1 Episode 2 - SuperHuman Law\She-Hulk - Attorney at Law (2022) S01E02 - SuperHuman Law [1080p] BluRay x264 [YTS].mkv",
        "she hulk attorney at law season 1 episode 3": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\She-Hulk (2022)\3. She-Hulk - Attorney at Law (2022) Season 1 Episode 3 - The People Vs. Emil Blonsky\She-Hulk - Attorney at Law (2022) S01E03 - The People Vs. Emil Blonsky [1080p] BluRay x264 [YTS].mkv",
        "she hulk attorney at law season 1 episode 4": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\She-Hulk (2022)\4. She-Hulk - Attorney at Law (2022) Season 1 Episode 4 - Is This Not Real Magic !\She-Hulk - Attorney at Law (2022) S01E04 - Is This Not Real Magic ! [1080p] BluRay x264 [YTS].mkv",
        "she hulk attorney at law season 1 episode 5": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\She-Hulk (2022)\5. She-Hulk - Attorney at Law (2022) Season 1 Episode 5 - Mean, Green and Straight Poured Into These Jeans\She-Hulk - Attorney at Law (2022) S01E05 - Mean, Green and Straight Poured Into These Jeans [1080p] BluRay x264 [YTS].mkv",
        "she hulk attorney at law season 1 episode 6": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\She-Hulk (2022)\6. She-Hulk - Attorney at Law (2022) Season 1 Episode 6 - Just Jen\She-Hulk - Attorney at Law (2022) S01E06 - Just Jen [1080p] BluRay x264 [YTS].mkv",
        "she hulk attorney at law season 1 episode 7": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\She-Hulk (2022)\7. She-Hulk - Attorney at Law (2022) Season 1 Episode 7 - The Retreat\She-Hulk - Attorney at Law (2022) S01E07 - The Retreat [1080p] BluRay x264 [YTS].mkv",
        "she hulk attorney at law season 1 episode 8": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\She-Hulk (2022)\8. She-Hulk - Attorney at Law (2022) Season 1 Episode 8 - Ribbit And Rip It\She-Hulk - Attorney at Law (2022) S01E08 - Ribbit And Rip It [1080p] BluRay x264 [YTS].mkv",
        "she hulk attorney at law season 1 episode 9": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\She-Hulk (2022)\9. She-Hulk - Attorney at Law (2022) Season 1 Episode 9 - Whose Show Is This !\9. She-Hulk - Attorney at Law (2022) S01E09 - Whose Show Is This ! [1080p] BluRay x264 [YTS].mkv",
        "smile 2": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Smile 2 (2024)\Smile 2 (2024) [1080p] BluRay x264 [YTS].mp4",
        "spider man": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Spider Man Series (2002 - 23)\1. Spider Man (2002)\Spider Man (2002) [1080p] x264 BluRay  [YTS].mp4",
        "spider man 2": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Spider Man Series (2002 - 23)\2. Spider Man 2 (2004)\Spider Man 2 (2004) [1080p] x264 [YTS].mp4",
        "spider man 3": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Spider Man Series (2002 - 23)\3. Spider Man 3 (2007)\Spider Man 3 (2007) [1080p] x264 [YTS].mp4",
        "the amazing spider man": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Spider Man Series (2002 - 23)\4. The Amazing Spider Man (2012)\The Amazing Spider Man (2012) [1080p] BluRay x264 [YTS].mp4",
        "the amazing spider man 2": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Spider Man Series (2002 - 23)\5. The Amazing Spider Man 2 (2014)\The Amazing Spider Man 2 (2014) [1080p] BluRay x264 [YTS].mp4",
        "spider man homecoming": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Spider Man Series (2002 - 23)\6. Spider Man - HomeComing (2017)\Spider Man - HomeComing (2017) [1080p x264] BluRay [YTS].mp4",
        "spider man into the spider verse": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Spider Man Series (2002 - 23)\7. Spider-Man Into The Spider-Verse (2018)\Spider-Man Into The Spider-Verse (2018) [1080p] BluRay x264 [YTS].mp4",
        "spider man far from home": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Spider Man Series (2002 - 23)\8. Spider Man - Far From Home (2019)\Spider Man - Far From Home (2019) [1080p]x264 Blu-ray [YTS].mp4",
        "spider man no way home": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Spider Man Series (2002 - 23)\9. Spider Man - No Way Home (2021)\Spider Man - No Way Home (2021) [1080p] x264 BluRay [YTS].mp4",
        "spider man across the spider verse": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Spider Man Series (2002 - 23)\10. Spider-Man Across The Spider-Verse (2023)\Spider-Man Across The Spider-Verse (2023) [1080p] BluRay x265 [YTS].mp4",
        "terrifier": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Terrifier Series (2017 - 24)\1. Terrifier (2017)\Terrifier (2017) [1080p] BluRay x264 [YTS].mp4",
        "terrifier 2": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Terrifier Series (2017 - 24)\2. Terrifier 2 (2022)\Terrifier 2 (2022) [1080p] BluRay x264 [YTS].mp4",
        "terrifier 3": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Terrifier Series (2017 - 24)\3. Terrifier 3 (2024)\Terrifier 3 (2024) [2160p] BluRay x265 [4K] [YTS].mkv",
        "the babysitter": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\The Babysitter Series (2017 - 20)\1. The Babysitter (2017)\The Babysitter (2017) [1080p] x264 BluRay [YTS].mp4",
        "the babysitter killer queen": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\The Babysitter Series (2017 - 20)\2. The Babysitter - Killer Queen (2020)\The BabySitter - Killer Queen (2020) [1080p] x264 BluRay [YTS].mp4",
        "the ghazi attack": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\The Ghazi Attack (2017)\The Ghazi Attack (2017) [1080p] BluRay x264 BluRay [YTS].mp4",
        "the incredible hulk": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\The Incredible Hulk (2008)\The Incredible Hulk (2008) [1080p] x264 Blu-Ray [YTS].mp4",
        "the tomorrow war": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\The Tomorrow War (2021)\The Tomorrow War (2021) [1080p] x264] BluRay [YTS].mp4",
        "thor": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Thor Series (2011 - 17)\1. Thor (2011)\Thor (2011) [1080p] x264 Blu-Ray [YTS].mp4",
        "thor the dark world": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Thor Series (2011 - 17)\2. Thor - The Dark World (2013)\Thor - The Dark World (2013) [1080p] x264 Blu-Ray [YTS].mp4",
        "thor ragnarok": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Thor Series (2011 - 17)\3. Thor - Ragnarok (2017)\Thor - Ragnarok (2017) [1080p] x264 Blu-Ray [YTS].mp4",
        "thor love and thunder": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Thor Series (2011 - 17)\4. Thor - Love & Thunder (2022)\Thor - Love &Thunder (2022) [1080p] BluRay x264 [YTS].mp4",
        "transformers": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Transformers Series (2007 - 23)\1. Transformers (2007)\Transformers (2007) [1080p] x264 BluRay [YTS].mp4",
        "transformers revenge of the fallen": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Transformers Series (2007 - 23)\2. Transformers II - Revenge Of The Fallen (2009)\Transformers II - Revenge Of The Fallen (2009) [1080p] x264 BluRay [YTS].mp4",
        "transformers dark of the moon": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Transformers Series (2007 - 23)\3. Transformers III - Dark Of The Moon (2011)\Transformers III - Dark Of The Moon (2011) [1080p] x264 BluRay [YTS].mp4",
        "transformers age of extinction": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Transformers Series (2007 - 23)\4. Transformers IV -  Age of Extinction (2014)\Transformers IV - Age Of Extinction (2014) [1080p] x264 BluRay [YTS].mp4",
        "transformers the last knight": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Transformers Series (2007 - 23)\5. Transformers V - The Last Knight (2017)\Transformers V - The Last Knight (2017) [1080p] x264 BluRay [YTS].mp4",
        "bumblebee": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Transformers Series (2007 - 23)\6. Bumblebee (2018)\Bumblebee (2018) [1080p] x264 BluRay [YTS].mp4",
        "transformers rise of the beasts": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Transformers Series (2007 - 23)\7. Transformers - Rise Of The Beasts (2023)\Transformers - Rise Of The Beasts (2023) [2160p] [4K] BluRay  [YTS].mkv",
        "venom": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Venom Series (2018 - 24)\1. Venom (2018)\Venom (2018) [1080p x264]BluRay [Dual Audio] [English + Hindi].mp4",
        "venom let there be carnage": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Venom Series (2018 - 24)\2. Venom - Let There Be Carnage (2021)\Venom - Let There Be Carnage (2021) [2160p] x265 BluRay [4K] [YTS].mkv",
        "venom the last dance": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Venom Series (2018 - 24)\3. Venom - The Last Dance (2024)\Venom - The Last Dance (2024) [2160p] BluRay x265 [4K] [YTS].mkv",
        "wanda vision season 1 episode 1": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Wanda Vision (2021)\Wanda Vision S01E01 - Filmed Before A Live Studio Audience (2021)\Wanda Vision S01E01 - Filmed Before A Live Studio Audience (2021) [1080p] x264 BluRay [YTS].mkv",
        "wanda vision season 1 episode 2": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Wanda Vision (2021)\Wanda Vision S01E02 - Don't Touch That Dial (2021)\Wanda Vision S01E02 - Don't Touch That Dial (2021) [1080p] x264 BluRay [YTS].mkv",
        "wanda vision season 1 episode 3": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Wanda Vision (2021)\Wanda Vision S01E03 - Now In Colour (2021)\Wanda Vision S01E03 - Now In Colour (2021) [1080p] x264 BluRay [YTS].mkv",
        "wanda vision season 1 episode 4": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Wanda Vision (2021)\Wanda Vision S01E04 - We Interrupt This Program (2021)\Wanda Vision S01E04 - We Interrupt This Program (2021) [1080p] x264 BluRay [YTS].mkv",
        "wanda vision season 1 episode 5": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Wanda Vision (2021)\Wanda Vision S01E05 - On A Very Special Episode.... (2021)\Wanda Vision S01E05 - On a Very Special Episode (2021) [1080p] x264 BluRay [YTS].mkv",
        "wanda vision season 1 episode 6": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Wanda Vision (2021)\Wanda Vision S01E06 - All-New Halloween Spooktacular! (2021)\Wanda Vision S01E06 - All-New Halloween Spooktacular! (2021) [1080p] x264 BluRay [YTS].mkv",
        "wanda vision season 1 episode 7": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Wanda Vision (2021)\Wanda Vision S01E07 - Breaking The Fourth Wall (2021)\Wanda Vision S01E07 - Breaking The Fourth Wall (2021) [1080p] x264 BluRay [YTS].mkv",
        "wanda vision season 1 episode 8": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Wanda Vision (2021)\Wanda Vision S01E08 - Previously On (2021)\Wanda Vision S01E08 - Previously On (2021) [1080p] x264 BluRay [YTS].mkv",
        "wanda vision season 1 episode 9": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\Wanda Vision (2021)\Wanda Vision S01E09 - The Series Finale (2021)\Wanda Vision S01E09 - The Series Finale  (2021) [1080p] x264 BluRay [YTS].mkv",
        "what if season 1 episode 1": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\What If... Series (2021)\What If... (2021) S01E01 - What If... Captain Carter Were The First Avenger [1080p] x264 BluRay [YTS].mkv",
        "what if season 1 episode 2": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\What If... Series (2021)\What If... (2021) S01E02 - What If... T'Challa Became A Star Lord  [1080p] x264 BluRay [YTS].mkv",
        "what if season 1 episode 3": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\What If... Series (2021)\What If... (2021) S01E03 - What If... World Lost It's Mightiest Heroes [1080p] x264 BluRay [YTS].mkv",
        "what if season 1 episode 4": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\What If... Series (2021)\What If... (2021) S01E04 - What If... Doctor Strange Lost His Heart Instead Of His Hands [1080p] x264 BluRay [YTS].mkv",
        "what if season 1 episode 5": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\What If... Series (2021)\What If... (2021) S01E05 - What If... Zombies [1080p] x264 BluRay [YTS].mkv",
        "what if season 1 episode 6": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\What If... Series (2021)\What If... (2021) S01E06 - What If... KillMonger Rescued Tony Stark [1080p] x264 BluRay [YTS].mkv",
        "what if season 1 episode 7": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\What If... Series (2021)\What If... (2021) S01E07 - What If... Thor Were An Only Child  [1080p] x264 BluRay [YTS].mkv",
        "what if season 1 episode 8": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\What If... Series (2021)\What If... (2021) S01E08 - What If... Ultron Won  [1080p] x264 BluRay [YTS].mkv",
        "what if season 1 episode 9": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\What If... Series (2021)\What If... (2021) S01E09 - What If... The Watcher Broke His Oath  [1080p] x264 BluRay [YTS].mkv",
        "x men": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\X-Men Collection (2000 - 19)\1. X-Men (2000) [1080p] BluRay x264 [Dual Audio] [English + Hindi]\X-Men (2000) [720p] x264 Blu-Ray [YTS].mkv",
        "x men united": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\X-Men Collection (2000 - 19)\2. X2 - X Men United (2003) [1080p] BluRay x264 [Dual Audio] [English + Hindi]\X2 - X Men United (2003) [720p] x264 Blu-Ray [YTS].mkv",
        "x men the last stand": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\X-Men Collection (2000 - 19)\3. X-Men - The Last Stand (2006) [1080p] BluRay x264 [Dual Audio] [English + Hindi ]\X-Men The Last Stand (2006) [720p] x264 Blu-Ray [YTS].mkv",
        "x men origins wolverine": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\X-Men Collection (2000 - 19)\4. X-Men - Origins Wolverine (2009) [1080p] BluRay x264 [Dual Audio] [English + Hindi ]\X-Men Origins Wolverine (2009) [720p] x264 Blu-Ray [YTS].mkv",
        "x men first class": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\X-Men Collection (2000 - 19)\5. X-Men - First Class (2011) [1080p] BluRay x264 [Dual Audio] [English + Hindi ]\X-Men First Class (2011) [720p] x264 Blu-Ray [YTS].mkv",
        "x men the wolverine": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\X-Men Collection (2000 - 19)\6. X-Men - The Wolverine (2013) [1080p] Bluray x264 [Dual Audio] [Eng + Hindi]\The Wolverine (2013) 1080p x264 Blu-ray [YIFY] [Dual Audio].mp4",
        "x men days of future past": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\X-Men Collection (2000 - 19)\7. X-Men - Days of Future Past (2014) [1080p] BluRay x264 [Dual Audio]\X-Men - Days of Future Past (2014) [1080p] x264 BluRay [YTS].mp4",
        "x men apocalypse": r"FF:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\X-Men Collection (2000 - 19)\8. X-Men - Apocalypse (2016) [1080p] Bluray x264 [Dual Audio] [Eng + Hindi]\X-Men Apocalypse (2016) [1080p] x264 Blu-Ray [YTS] [Dual Audio].mp4",
        "x men logan": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\X-Men Collection (2000 - 19)\9. X-Men - Logan (2017) [1080p] Bluray x264 [Dual Audio] [Eng + Hindi]\Logan (2017)[1080p] x264 Blu-Ray [YTS] [Dual Audio].mp4",
        "x men dark phoenix": r"F:\My Personal Backup\Local 'Disk D' Files\My Movies & Web-Series Collection\X-Men Collection (2000 - 19)\10. X-Men - Dark Phoenix (2019) [1080p] Bluray x264 [Dual Audio] [Eng + Hindi]\Dark Phoenix (2019) [1080p] x264 Blu-Ray [YTS].mp4"
    }

    # Local music library
    songs = [
        ["panda", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Desiigner - Panda.mp3"],
        ["believer", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Imagine Dragons - Believer (Lyrics)_256k.mp3"],
        ["faded", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Alan Walker - Faded.mp3"],
        ["aa toh sahi", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Aa Toh Sahii Song (Lyrics) _ Judwaa 2 _ Varun _ Jacqueline _ Taapsee _ Meet Bros.mp3"],
        ["aag lage chahe basti mai", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Aag Lage Chahe Basti Mai _ OFFICIAL VIDEO _ SIRAZEE _ Hansraj Raghuwanshi _ New .mp3"],
        ["aage chal", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\AAGE CHAL (OFFICIAL VIDEO) - RAFTAAR _ SAURABH LOKHANDE _ !LLMIND _ KALAMKAA_256k.mp3"],
        ["aasmaan ko chukar dekha", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Aasmaan ko chukar Dekha lyrics video __ Returns of Hanuman __ video song __ lyri_256k.mp3"],
        ["buzz", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Aastha Gill - Buzz feat Badshah _ Priyank Sharma _ Official Music Video.mp3"],
        ["saara india", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Aastha Gill - Saara India _ Priyank Sharma _ Mixsingh _ Arvindr Khaira _ Nikk.mp3"],
        ["abhi toh party shuru hui hai", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\'Abhi Toh Party Shuru Hui Hai' FULL VIDEO Song _ Khoobsurat _ Badshah _ Aastha.mp3"],
        ["above all", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Above All (Official Video) Jassa Dhillon _ Gur Sidhu _ New Punjabi Song 2021 _ P.mp3"],
        ["adhi adhi raat", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Adhi Adhi Raat (Official B&W Video) _ Bilal Saeed _ Latest Punjabi Songs 2020 _ .mp3"],
        ["afsanay", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\AFSANAY - Young Stunners _ Talhah Yunus _ Talha Anjum _ Prod. By Jokhay (Officia.mp3"],
        ["right now", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Akon - Right Now (Na Na Na) (Lyrics).mp3"],
        ["Lily", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Alan Walker - Lily ft. K-391 & Emelie Hollow (Official Lyric Video).mp3"],
        ["spectre", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Alan Walker - The Spectre.mp3"],
        ["on my way", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Alan Walker, Sabrina Carpenter & Farruko  - On My Way.mp3"],
        ["alvitsa", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\ALEX&RUS - ????? ?????? (Official Video 2019).mp3"],
        ["angaar", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Angaar (Official Video) - IKKA Ft. Raftaar _ Sez On The Beat _ Mass Appeal India.mp3"],
        ["amake amar moto thakte dao", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Anupam Roy - Amake Amar Moto Thakte Dao FULL SONG.mp3"],
        ["roxanne", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Arizona Zervas - ROXANNE (Official Video).mp3"],
        ["billie eilish", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Armani White - BILLIE EILISH._256k.mp3"],
        ["hurts so good", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Astrid S - Hurts So Good_256k.mp3"],
        ["atif aslam gima mashup", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Atif Aslam GIMA Mashup.mp3"],
        ["runaway", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\AURORA - Runaway.mp3"],
        ["sweet but psycho", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Ava Max - Sweet but Psycho (Lyrics).mp3"],
        ["don't compare me", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Avi Khurl - Don't Compare Me (Official Lyric Video)_256k.mp3"],
        ["the nights", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Avicii - The Nights (Lyrics).mp3"],
        ["aww tera happy birthday", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Aww Tera Happy Bday_ABCD 2 _Varun Dhawan Shraddha Kapoor _Sachin - Jigar _D.Sold.mp3"],
        ["rolex", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Ayo & Teo - Rolex (Official Video).mp3"],
        ["dus bahane", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Baaghi 3- Dus Bahane 2.0 _ Vishal & Shekhar FEAT. KK, Shaan & Tulsi Kumar _ Tige.mp3"],
        ["baby girl", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Baby Girl _ Guru Randhawa Dhvani Bhanushali _ Remo D'Souza _ Bhushan Kumar.mp3"],
        ["bad munda", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\BAD MUNDA - Jass Manak Ft. Emiway Bantai (Full Video) Satti Dhillon _ Deep Jandu.mp3"],
        ["baawla", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Badshah - Baawla _ Uchana Amit Ft. Samreen Kaur _ Saga Music _ Music Video _ New.mp3"],
        ["bad boy bad girl", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Badshah � Bad Boy x Bad Girl (Official Video) _ Mrunal Thakur _ Nikhita Gandhi _.mp3"],
        ["genda phool", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Badshah - Genda Phool _ JacquelineFernandez _ Payal Dev _ Official Music Video 2.mp3"],
        ["mercy", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Badshah - Mercy feat. Lauren Gottlieb_ Lyrics Video.mp3"],
        ["paagal", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Badshah _ Paagal _ Official Music Video _ Latest Hit Song 2019.mp3"],
        ["bam bhole", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Bam Bhole __ Viruss __ ACME MUZIC __ New Songs 2017.mp3"],
        ["bamb", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\BAMB Song- Sukh-E Muzical Doctorz Feat. Badshah _ Jaani.mp3"],
        ["bambholle", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\BamBholle - Laxmii _ Akshay Kumar _ Viruss _ Ullumanati.mp3"],
        ["bnanaza mashup", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Bananza (Belly Dancer) x Neon Park [TikTok Mashup] (Lyrics) 'Just wanna see you .mp3"],
        ["bandook meri laila", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Bandook Meri Laila (From 'A Gentleman') (feat. Raftaar, Sidharth Malhotra).mp3"],
        ["banjaara", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Banjaara Lyrical Video _ Ek Villain _ Slowed + Reverb _ Music series_256k.mp3"],
        ["bassnectar", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Bassnectar � Speakerbox ft. Ohana Bam & Lafa Taylor [F8 Remix] (The Fate of the .mp3"],
        ["batman", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\BATMAN (OFFICIAL VIDEO) - AGHOR FT. KR$NA _ PROD. BY A-SHOCK _ KALAMKAAR_256k.mp3"],
        ["be free", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Be Free (Pallivaalu Bhadravattakam) ft. Vandana Iyer.mp3"],
        ["bekhayali", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Bekhayali Full Song _ Kabir Singh _ Shahid K,Kiara A_Sandeep Reddy Vanga _ Sache.mp3"],
        ["benz", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\BENZ - Young Stunners _ Talhah Yunus _ Talha Anjum _ Jokhay (Official Music Vide_256k.mp3"],
        ["berywam the best of six", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Berywam - 6 Best Songs Of 2019 (Beatbox).mp3"],
        ["berywam beriddim", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Berywam - Beriddim (Clip Officiel).mp3"],
        ["berywam bum bum tam tam", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Berywam - Bum Bum Tam Tam (MC Fioti - KondZilla) In 5 Styles - Beatbox.mp3"],
        ["berywam give it up", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Berywam - Give It Up (Official Video).mp3"],
        ["berywam mi gente", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Berywam - Mi Gente (J Balvin, Willy William Cover) In 5 Styles - Beatbox.mp3"],
        ["berywam o fortuna", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Berywam - O Fortuna (Carl Orff) - Beatbox.mp3"],
        ["berywam shape of you", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Berywam - Shape Of You (Ed Sheeran Cover) - Beatbox.mp3"],
        ["berywam taki taki", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Berywam - Taki Taki (DJ Snake) - Beatbox.mp3"],
        ["better now mashup", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\BETTER NOW x WITHOUT ME [Mashup] _ Halsey, Post Malone, Juice WRLD.mp3"],
        ["bewafa", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Bewafa [Slowed+Reverb] - Imran Khan _ Music lovers _ Textaudio __256k.mp3"],
        ["bewajah", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Bewajah _ Full Audio Song _ Sanam Teri Kasam _ Harshvardhan, Mawra _ Himesh Resh.mp3"],
        ["bezubaan kab se", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Bezubaan Kab Se _ Street Dancer 3D _ Varun D, Shraddha K _ Siddharth B, Jubin N,.mp3"],
        ["bhromor", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Bhromor ?????  _ Full Video song _ PRAKTAN _ Surojit Chatterjee _ Prosenjit & Ri.mp3"],
        ["mans not hot", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\BIG SHAQ - MANS NOT HOT (MUSIC VIDEO).mp3"],
        ["lovely", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Billie Eilish, Khalid - lovely.mp3"],
        ["blues eyes", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Blue Eyes Honey Singh (Lyrical Video) Official _ Blockbuster Song Of 2013.mp3"],
        ["bolo har har har", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\BOLO HAR HAR HAR  Video Song _  SHIVAAY Title Song _  Ajay Devgn _  Mithoon Bads.mp3"],
        ["bom diggy diggy bom bom", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Bom Diggy Diggy  (Full Audio) _ Zack Knight _ Jasmin Walia _ Sonu Ke Titu Ki Swe.mp3"],
        ["aathma ramma", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Brodha V - Aathma Raama [Music Video]_256k.mp3"],
        ["let em talk", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Brodha V - Let Em Talk [Music Video]_256k.mp3"],
        ["brown kudi", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\BROWN KUDI - ABEER ARORA (Brown Munde Remix) _ AP Dhillon _ Gurinder Gill.mp3"],
        ["brown munde", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\BROWN KUDI - ABEER ARORA (Brown Munde Remix) _ AP Dhillon _ Gurinder Gill.mp3"],
        ["brown munde mashup", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Brown Munde Mashup _ No Competition X Brown Munde X Rockstar _ DJ Robby _ Musica.mp3"],
        ["brown kudi remix", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Brown Munde X Brown Kudi _ Remix _ Dj Dalal London _ AP Dhillon _ Gurinder Gill .mp3"],
        ["brown rang", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Brown Rang (8D AUDIO) - Yo Yo Honey Singh _ Bass Boosted _ 8d Punjabi Songs.mp3"],
        ["burjkhalifa", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Burjkhalifa _ Laxmii _ Akshay Kumar _ Kiara Advani _ Nikhita Gandhi _ Shashi-Dj .mp3"],
        ["DJ Harshal Mashup", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Buzz x Friends x Daru Badnaam x Swalla x Taki Taki _ DJ Harshal Mashup _ Sunix T.mp3"],
        ["cuba", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Calvin Harris - C.U.B.A. (Official Audio).mp3"],
        ["havana", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Camila Cabello - Havana (Audio) ft. Young Thug.mp3"],
        ["on and on", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Cartoon - On & On (Official Music Video).mp3"],
        ["jhootha", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Celina Sharma & Emiway Bantai - Jhootha (Official Video)_256k.mp3"],
        ["chaar churiyan", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Chaar Churiyan (Full Song) _ Inder Nagra Feat. Badshah _ Latest Punjabi Songs 20.mp3"],
        ["chahun main ya na", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Chahun Main ya na Lyrics 'Aashiqui 2' _ Arijit Singh Palak Muchhal _.mp3"],
        ["chal wahan jaate hain", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Chal Wahan Jaate Hain Lyrics _ Arijit Singh _ Tiger Shroff, Kriti Sanon _ Amaal .mp3"],
        ["chamma chamma", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Chamma Chamma Full Video - Fraud Saiyaan _ Elli AvrRam, Arshad _ Neha Kakkar, Ta.mp3"],
        ["chandigarh mein", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Chandigarh Mein _ Good Newwz _ Akshay Kumar, Kareena, Diljit, Kiara_ Badshah, Ha.mp3"],
        ["attention", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Charlie Puth - Attention [Official Video].mp3"],
        ["cheap thrills mashup", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\CHEAP THRILLS - SUSH & YOHAN MASHUP _ VDJ GOKU _ � SIA � J.BIEBER � JUICE WLRD �.mp3"],
        ["cheez badi", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Cheez Badi  Full Video _ Machine _ Mustafa & Kiara Advani _ Udit Narayan & Neha .mp3"],
        ["pyro", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Chester Young and Castion - PYRO.mp3"],
        ["care ni karda", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Chhalaang- Care Ni Karda _ Rajkummar R, Nushrratt B _ Yo Yo Honey Singh, Alfaaz,.mp3"],
        ["chogada", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Chogada Full Video Song _ Loveyatri _ Aayush Sharma _ Warina Hussain _ Darshan R.mp3"],
        ["under the influence", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Chris Brown - Under The Influence (Lyrics)_256k.mp3"],
        ["chull", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Chull - Fazilpuria _ feat. Badshah ft. Badshah.mp3"],
        ["chunar", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Chunar Full Song _ Disney's ABCD 2 _ Varun Dhawan - Shraddha Kapoor _ Arijit Sin.mp3"],
        ["cicatrici", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Cicatrici_256k.mp3"],
        ["whoopty", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\CJ - WHOOPTY [Official Music Video].mp3"],
        ["love nwantiti", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\CKay - Love Nwantiti (Acoustic Version).mp3"],
        ["love nwantiti mashup", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Ckay - Love Nwantiti X Bollywood Mashup  _  (NEELESH Mashup).mp3"],
        ["rockabye", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Clean Bandit - Rockabye (feat. Sean Paul & Anne-Marie) [Official Video].mp3"],
        ["symphony", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Clean Bandit - Symphony (Lyrics) feat. Zara Larsson.mp3"],
        ["tivk tock", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Clean Bandit and Mabel - Tick Tock (feat. 24kGoldn) [Official Video].mp3"],
        ["coco mood remix", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Coco X Mood - 24kGoldn (MASHUP COVER)_144p-mc.mp3"],
        ["coldplay", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Coldplay - Hymn For The Weekend (Official Video).mp3"],
        ["criminal", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Criminal (Full Song) Ra.One' _ ShahRukh Khan _ Kareena Kapoor.mp3"],
        ["rockstar", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\DaBaby � ROCKSTAR FT RODDY RICCH [Audio].mp3"],
        ["dura", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Daddy Yankee - Dura (Video Oficial).mp3"],
        ["gasolina", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Daddy Yankee - Gasolina (Video Lyric Oficial)_256k.mp3"],
        ["que tire pa", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Daddy Yankee - Que Tire Pa' 'Lante (Video Oficial).mp3"],
        ["con calma", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Daddy Yankee & Snow - Con Calma (Video Oficial).mp3"],
        ["daku", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\DAKU _ INDERPAL MOGA _ CHANI NATTAN _ NEW PUNJABI SONG _ LATEST PUNJABI SONG 202_256k.mp3"],
        ["damn", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Damn _ Raftaar Ft. KR$NA _ Mr. Nair.mp3"],
        ["dangal", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Dangal - Title Track _ Lyrical Video _ Dangal _ Aamir Khan _ Pritam _ Amitab_256k.mp3"],
        ["darkhaast", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\DARKHAAST SONG (LYRICS) _ ARIJIT SINGH, SUNIDHI CHAUHAN _ MITHOON, SAYEED Q _ AJ.mp3"],
        ["daru badnaam", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Daru Badnaam _ Kamal Kahlon & Param Singh _ Official Video _ Latest Punjabi Vira.mp3"],
        ["say my name", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\David Guetta, Bebe Rexha & J Balvin - Say My Name (Official Video).mp3"],
        ["run free", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Deep Chills - Run Free (feat. IVIE) (Official Audio) TikTok @shoechange.mp3"],
        ["sugar and brownies", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\DHARIA - Sugar & Brownies (by Monoir) [Official Video].mp3"],
        ["dheeme dheeme", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Dheeme Dheeme - Tony Kakkar ft. Neha Sharma _ Official Music Video.mp3"],
        ["dhundhala", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Dhundhala - Yashraj, Talwiinder, Dropped Out_256k.mp3"],
        ["dil chahiye", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Dil Chahiye (Lyrics) Neha Kakkar.mp3"],
        ["dil diyan gallan", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Dil Diyan Gallan Song _ Tiger Zinda Hai _ Salman Khan _ Katrina Kaif _ Atif Asla.mp3"],
        ["dil dooba mashup", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Dil Dooba x Get Into It (Lo-Fi Mix)Sonu Nigam x Doja Cat [Bass Boosted].mp3"],
        ["dil ko karaar aaya", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Dil Ko Karaar Aaya - Sidharth Shukla & Neha Sharma _ Neha Kakkar & YasserDesai _.mp3"],
        ["proper patola", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Diljit Dosanjh - Proper Patola Lyric _ Badshah ft. Badshah.mp3"],
        ["dilliwaliye", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\DilliWaliye (Full Video) _ Bilal Saeed _ Neha Kakkar _ Latest Punjabi Songs 2018.mp3"],
        ["get low", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Dillon Francis, DJ Snake - Get Low (Video).mp3"],
        ["dior polozer", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\DIOR - ????????? - Polozhenie (T3NZU Remix).mp3"],
        ["three fifty nine", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\DIVINE - 3-59 AM _ Prod. by Stunnah Beatz _ Official Music Video.mp3"],
        ["four ten", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\DIVINE - 4.10 _ Official Music Video_256k.mp3"],
        ["baazigar", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\DIVINE - Baazigar feat. Armani White _ Prod. by Karan Kanchan _ Official Mus_256k.mp3"],
        ["bandana", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\DIVINE - BANDANA GANG Feat. Sikander Kahlon _ Official Video _ SHUTDOWN.mp3"],
        ["chaabi wala bandar", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\DIVINE - Chaabi Wala Bandar (Quality Control) _ Prod. by Stunnah Beatz.mp3"],
        ["chal bombay", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\DIVINE � Chal Bombay _ Official Music Video.mp3"],
        ["gandhi money", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\DIVINE - Gandhi Money _ Official Music Video (Prod. by Phenom).mp3"],
        ["kaam 25", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\DIVINE - Kaam 25 _ Sacred Games (Prod. by Phenom).mp3"],
        ["mirchi", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\DIVINE - MIRCHI Feat. Stylo G, MC Altaf & Phenom _ Official Music Video.mp3"],
        ["rider", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\DIVINE - RIDER Feat. Lisa Mishra _ Prod. by Kanch, Stunnah Beatz _ Official Musi.mp3"],
        ["satya", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\DIVINE - Satya _ Prod. by Karan Kanchan _ Official Music Video.mp3"],
        ["teesri manzil", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\DIVINE - Teesri Manzil (Prod. by Phenom).mp3"],
        ["champion", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\DJ Bravo - Champion (Official Lyric Video).mp3"],
        ["kul", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Dj Kantik - Kul (Original Mix).mp3"],
        ["i am the one", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\DJ Khaled - I'm The One ft. Justin Bieber, Quavo, Chance the Rapper, Lil Wayne.mp3"],
        ["no brainer", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\DJ Khaled - No Brainer (Official Video) ft. Justin Bieber, Chance the Rapper, Qu.mp3"],
        ["magenta riddim", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\DJ Snake - Magenta Riddim.mp3"],
        ["taki taki", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\DJ Snake - Taki Taki ft. Selena Gomez, Ozuna, Cardi B.mp3"],
        ["bird machine", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\DJ Snake (feat. Alesia) - Bird Machine (Jingle Bells Edition).mp3"],
        ["let me love you", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\DJ Snake ft. Justin Bieber - Let Me Love You [Lyric Video].mp3"],
        ["loco contigo", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\DJ Snake, J. Balvin, Tyga - Loco Contigo.mp3"],
        ["sexy girl", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\DJ Snake, Ozuna, Megan Thee Stallion, LISA of BLACKPINK - SG (Official Music Vid.mp3"],
        ["bag", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\DIVINE Feat. KR$NA - Bag _ Official Lyric Video _ SHUTDOWN.mp3"],
        ["danza kuduro", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Don Omar - Danza Kuduro ft. Lucenzo_256k.mp3"],
        ["no idea", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Don Toliver - No Idea [Official Music Video]_256k.mp3"],
        ["don't mind", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\DONT MIND - Young Stunners _ Talhah Yunus _ Talha Anjum _ Rap Demon (Official Au.mp3"],
        ["woofer", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Dr Zeus - Woofer Official Song _ Snoop Dogg _ Zora Randhawa _ Nargis Fakhri.mp3"],
        ["god's plan", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Drake - God's Plan.mp3"],
        ["kiki", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Drake - Kiki Do You Love Me (Music Video).mp3"],
        ["one dance", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Drake - One Dance (Lyrics) ft. Wizkid & Kyla.mp3"],
        ["skechers", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\DripReport � Skechers (feat. Badshah) _ Official Video.mp3"],
        ["driving slow", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Driving Slow _ Badshah _ Official Music Video _ Panasonic Mobile MTV Spoken Word.mp3"],
        ["droptop", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\DROPTOP - AP Dhillon _ Gurinder Gill _ Gminxr [Official Music Video]_256k.mp3"],
        ["dua karo", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Dua Karo' Video _ Street Dancer 3D _ Varun Dhawan,Shraddha K _ Arijit Singh, Boh.mp3"],
        ["duji vaar pyar", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Duji Vaar Pyar _ Sunanda Sharma _ Sukh-E _ Jaani _ Arvindr K _ Official Lyric Vi.mp3"],
        ["arcade", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Duncan Laurence - Arcade (Lyrics) ft. FLETCHER.mp3"],
        ["close eyes", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\DVRST - Close Eyes (Lyrics)_256k.mp3"],
        ["rave", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Dxrk ??? - RAVE (Official Visualizer)_256k.mp3"],
        ["bad habits", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Ed Sheeran - Bad Habits [Official Video]_256k.mp3"],
        ["beautiful people", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Ed Sheeran - Beautiful People (feat. Khalid) [Official Lyric Video].mp3"],
        ["perfect", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Ed Sheeran - Perfect (Lyrics).mp3"],
        ["shape of you", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Ed Sheeran - Shape of You [Official Video].mp3"],
        ["ek number", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Ek Number Full Audio Song _ Sanam Teri Kasam.mp3"],
        ["eksho bochor dhorey", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Eksho Bochor Dhorey by Arijit Singh - OFFICIAL VIDEO - - East Bengal Ultras _256k.mp3"],
        ["love me like you do", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Ellie Goulding - Love Me Like You Do (Official Video).mp3"],
        ["hate me", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Ellie Goulding & Juice WRLD - Hate Me (Lyrics).mp3"],
        ["godzilla", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Eminem - Godzilla ft. Juice WRLD (Directed by Cole Bennett).mp3"],
        ["mockingbird", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Eminem - Mockingbird [Official Music Video]_256k.mp3"],
        ["not afraid", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Eminem - Not Afraid.mp3"],
        ["rap god", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Eminem - Rap God (Explicit).mp3"],
        ["sing for the moment", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Eminem - Sing For The Moment (Lyrics)_256k.mp3"],
        ["vemon", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Eminem - Venom.mp3"],
        ["chalte firte", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\EMIWAY - CHALTE FIRTE FT. SWAALINA (PROD BY MEME MACHINE) (OFFICIAL MUSIC VIDEO).mp3"],
        ["chusamba", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\EMIWAY - CHUSAMBA (OFFICIAL MUSIC VIDEO) (EXPLICIT)_256k.mp3"],
        ["firse machayenge", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\EMIWAY - FIRSE MACHAYENGE (OFFICIAL MUSIC VIDEO).mp3"],
        ["grind", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\EMIWAY - GRIND (PROD. FLAMBOY) (OFFICIAL MUSIC VIDEO)"],
        ["ath parche", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\8 Parche _ Baani Sandhu _ Gur Sidhu _ Gurneet Dosanjh _ New Punjabi Song 2019 _ .mp3"],
        ["company", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\24kGoldn - Company (Official Audio) ft. Future.mp3"],
        ["mood", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\24kGoldn - Mood (Live From The Ellen DeGeneres Show) ft. iann dior.mp3"],
        ["valentino", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\24KGOLDN - VALENTINO _ MAJORSTAGE STUDIO PERFORMANCE.mp3"],
        ["two ninty five", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\295 (Official Audio) _ Sidhu Moose Wala _ The Kidd _ Moosetape_256k.mp3"],
        ["2020 new year mashup", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\2020 YEAR END MASHUP - SUSH & YOHAN (BEST 120+ SONGS OF 2020).mp3"],
        ["2021 new year mashup", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\2021 YEAR END MASHUP - SUSH & YOHAN (BEST 130+ SONGS OF 2021).mp3"],
        ["khatam hue wannde", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\EMIWAY - KHATAM HUE WAANDE (Prod.YOKI) (OFFICIAL MUSIC VIDEO).mp3"],
        ["kr lawda sign", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\EMIWAY - KR L$DA SIGN (OFFICIAL VIDEO) (EXPLICIT)_256k.mp3"],
        ["ring ring", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\EMIWAY - RING RING ft. MEME MACHINE (OFFICIAL MUSIC VIDEO).mp3"],
        ["shy", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\EMIWAY - SHY (PROD. MEME MACHINE) (OFFICIAL MUSIC VIDEO)_256k.mp3"],
        ["jamaica to india", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\EMIWAY BANTAI X CHRIS GAYLE (UNIVERSEBOSS) - JAMAICA TO INDIA (PROD BY TONY JAME.mp3"],
        ["machayenge", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\EMIWAY- MACHAYENGE  (PROD BY.TONY JAMES).mp3"],
        ["eshay", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Eshay.mp3"],
        ["sweet dreams", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Eurythmics - Sweet Dreams (Lyrics)_256k.mp3"],
        ["everyday normal guy two", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Everyday Normal Guy 2 - JonLajoie (Lyrics) _ Terjemahan Lirik.mp3"],
        ["excuses", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Excuses (Official Video) _ AP Dhillon _ Gurinder Gill _ Intense.mp3"],
        ["arena", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Fabian Mazur & Snavs - Arena_256k.mp3"],
        ["hey ma", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Fast & Furious 8 - Song ( Pitbull & J Balvin - Hey ma ft. Camila Cabello ).mp3"],
        ["murder remix", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Fast & Furious 8 'Murder (feat. 21 Savage) (Remix)'.mp3"],
        ["my angel", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Fast and Furious 7 My Angel - Prince Royce Song Lyrics.mp3"],
        ["work from home", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Fifth Harmony - Work from Home ft. Ty Dolla $ign.mp3"],
        ["worth", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Fifth Harmony - Worth It ft. Kid Ink.mp3"],
        ["filhall", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\FILHALL _ Akshay Kumar Ft Nupur Sanon _ BPraak _ Jaani _ Arvindr Khaira _ Ammy V.mp3"],
        ["first kiss", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\First Kiss- Yo Yo Honey Singh Ft. Ipsitaa _ Bhushan Kumar _ Lil Golu, Singhsta, .mp3"],
        ["low", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Flo Rida - Low ft. T-Pain [Apple Bottom Jeans] (Lyrics).mp3"],
        ["remember the name", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Fort Minor - Remember The Name (Lyrics)_256k.mp3"],
        ["baap se", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\FOTTY SEVEN - BAAP SE ft. KR$NA _ ASLI INDEPENDENT EP _ KALAMKAAR.mp3"],
        ["boht tej", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Fotty Seven feat Badshah _ Boht Tej _ Latest Rap Song 2020.mp3"],
        ["freeverse feast", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Fotty Seven feat Badshah _ Boht Tej _ Latest Rap Song 2020.mp3"],
        ["freeverse feast", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\FREEVERSE FEAST LYRICS - Emiway Bantai (Jallad) _ Seedha Takeover _ Dax.mp3"],
        ["unforgettable", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\French Montana - Unforgettable Ft. Swae Lee.mp3"],
        ["writing on the wall", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\French Montana - Writing on the Wall (Official Audio) ft. Post Malone, Cardi B, _256k.mp3"],
        ["mere sohneya", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Full Song- Mere Sohneya _ Kabir Singh _ Shahid K, Kiara A, Sandeep V _ Sachet - .mp3"],
        ["o saki saki", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Full Song- O SAKI SAKI _ Batla House _ Nora Fatehi, Tanishk B,Neha K,Tulsi K, B .mp3"],
        ["pehla pyaar", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Full Song- Pehla Pyaar _ Kabir Singh _ Shahid Kapoor, Kiara Advani _ Armaan Mali.mp3"],
        ["sip sip two point o", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Full Song- Sip Sip 2.0 _ Street Dancer 3D _ Varun D, Shraddha K _ Garry S, Jasmi.mp3"],
        ["tujhe kitna chahein aur", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Full Song- Tujhe Kitna Chahein Aur (Film Version) _ Kabir Singh _ Shahid K, Kiar.mp3"],
        ["lagdi lahore", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Full Song-LAGDI LAHORE DI_Street Dancer 3D _ Varun D,Shraddha K, Nora F _Guru Ra.mp3"],
        ["tera ban jaunge", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Full Song-Tera Ban Jaunga _ Kabir Singh _ Shahid K, Kiara A, Sandeep V _ Tulsi K.mp3"],
        ["akh lad jaave", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Full Video- Akh Lad Jaave _ Loveyatri _ Aayush S_Warina H _Badshah, Tanishk Bagc.mp3"],
        ["chak lein de", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Full Video- 'Chak Lein De' _ Chandni Chowk To China _ Akshay Kumar, Deepika _256k.mp3"],
        ["illegal weapon two point o", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Full Video -Illegal Weapon 2.0_Street Dancer 3D _Varun D,Shraddha K,Nora_Tanishk.mp3"],
        ["kamariya", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Full Video- Kamariya _ STREE _ Nora Fatehi _ Rajkummar Rao _ Aastha Gill, Divya .mp3"],
        ["mile sur", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Full Video- Mile Sur _Street Dancer 3D _ Varun, Shraddha, Prabhu D_Navraj H, Sha.mp3"],
        ["ay vamos", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Furious 7 - Soundtrack @8 ( J Balvin - Ay Vamos ).mp3"],
        ["life is good", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Future - Life Is Good (Official Music Video) ft. Drake.mp3"],
        ["mask off", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Future - Mask Off (Official Music Video).mp3"],
        ["gallan goriyan", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Gallan Goriyan Song _ Feat. John Abraham, Mrunal Thakur _ Dhvani Bhanushali, Taz.mp3"],
        ["gallan kardi", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Gallan Kardi Lyrical - Jawaani Jaaneman _ Saif Ali Khan, Tabu, Alaya F_Jazzy B, .mp3"],
        ["dholida", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Gangubai Kathiawadi _ Dholida _ Sanjay Leela Bhansali _ Alia Bhatt _ Officia_256k.mp3"],
        ["garmi", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Garmi Song _ Street Dancer 3D _ Varun D, Nora F, Shraddha K, Badshah, Neha K _ R.mp3"],
        ["ghana kasoota", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Ghana Kasoota _@Raftaar _ Surbhi Jyoti _ @Rashmeet Kaur _ Avvy Sra _ Latest Hit .mp3"],
        ["ghost", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Ghost - Mary On A Cross_256k.mp3"],
        ["give me some sunshine", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Give Me Some Sunshine - 3 Idiots _ Aamir Khan, Madhavan, Sharman J _ Suraj Jagan.mp3"],
        ["heat waves", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Glass Animals - Heat Waves (Official Video)_256k.mp3"],
        ["coisa boa", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Gloria Groove - Coisa Boa_256k.mp3"],
        ["gumaan", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\GUMAAN - Young Stunners _ Talha Anjum _ Talhah Yunus _ Prod. By Jokhay (Official.mp3"],
        ["downtown", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Guru Randhawa- Downtown (Official Video) _ Bhushan Kumar _ DirectorGifty _ Vee _.mp3"],
        ["high rated gabru", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Guru Randhawa- High Rated Gabru Official Song _ DirectorGifty _ T-Series.mp3"],
        ["lahore", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Guru Randhawa- Lahore (Official Video) Bhushan Kumar _ DirectorGifty _ T-Series.mp3"],
        ["made in india", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Guru Randhawa- MADE IN INDIA _ Bhushan Kumar _ DirectorGifty _ Elnaaz Norouzi _ .mp3"],
        ["guru randhawa mashup", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Guru Randhawa Mashup _ DJ Shadow Dubai _ 2018 _ Biggest Hits.mp3"],
        ["haal-e-dil", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Haal-E-Dil (Male Version) _ Full Audio Song _ Sanam Teri Kasam _ Harshvardhan, M.mp3"],
        ["halsey", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Halsey - Without Me (Lyrics).mp3"],
        ["hanuman chalisa", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Hanuman Chalisa Super Fast __ Hanuman Chalisa __ ?????? ??????.mp3"],
        ["backbone", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Hardy Sandhu - Backbone _ Jaani _ B Praak _ Zenith Sidhu Lyrics.mp3"],
        ["jee kar daa", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Harrdy Sandhu  - Jee Karr Daa _ Amyra Dastur _ Akull _ Mellow D  _ Official Musi.mp3"],
        ["kya baat ay", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Harrdy Sandhu - Kya Baat Ay _ Jaani _ B Praak _  Arvindr Khaira _ Official Music.mp3"],
        ["de de pyaar de", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\HAULI HAULI - De De Pyaar De _ Ajay Devgn, Tabu, Rakul _ Neha Kakkar, Garry Sand.mp3"],
        ["sahara", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Hensonn-Sahara_256k.mp3"],
        ["her", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Her (Official Audio) - Shubh_256k.mp3"],
        ["hip hop jam", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Hip-Hop Jam Special Trail 1.mp3"],
        ["overdrive", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Hi-Rez - Overdrive (Tech N9ne, KR$NA, Joell Ortiz, Twista, Bizzy Bone, A-F-R-O) _256k.mp3"],
        ["hook up", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Hook Up Song -  Student Of The Year 2 _ Tiger Shroff & Alia _ Vishal and Shekhar.mp3"],
        ["shaitan ka saala", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Housefull 4- Shaitan Ka Saala Video _ Akshay Kumar _ Sohail Sen Feat. Vishal Dad.mp3"],
        ["humnava", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Humnava [Slowed+Reverb] Papon _ Hamari Adhuri Kahani _ SV Lofi_256k.mp3"],
        ["humnava mere", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Humnava Mere [Slowed+Reverb] Song Lyrics _ Jubin Nautiyal_256k.mp3"],
        ["hurt me", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Hurt Me - ChrispyD x YKD Jah (Prod. ross gossage & Nox Beatz).mp3"],
        ["i am urban desi remix", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\I am Urban Desi (Remix) _ Mickey Singh _ Punjabi Medley Mashup _ Dj Harsh Sharma.mp3"],
        ["i really like to party", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\i really like to party, i really like your body (tiktok version) lyrics Sad Girl.mp3"],
        ["level up", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\IKKA Ft. DIVINE & Kaater - Level Up (Official Video ) _ Mass Appeal India _ New .mp3"],
        ["bad liar", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Imagine Dragons - Bad Liar (Lyric Video).mp3"],
        ["believer", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Imagine Dragons - Believer (Lyrics)_256k.mp3"],
        ["bones", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Imagine Dragons - Bones (Official Music Video)_256k.mp3"],
        ["enemy", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Imagine Dragons x J.I.D - Enemy (from the series Arcane League of Legends)_256k.mp3"],
        ["amplifier", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Imran Khan - Amplifier (Official Music Video)_256k.mp3"],
        ["imaginary", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Imran Khan - Imaginary (Official Music Video)_256k.mp3"],
        ["knightridah", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Imran Khan - Knightridah (Official Music Video)_256k.mp3"],
        ["industry baby mashup", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Industry Baby � Nagada Sang Dhol (Sush & Yohan Mashup).mp3"],
        ["instasamka", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\INSTASAMKA - ???????? ??????? (prod. realmoneyken)_256k.mp3"],
        ["isa mashup", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Isa Mashup - Tp � Sush & Yohan � Nostalgic Bollywood Vibe.mp3"],
        ["ishare tere", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\ISHARE TERE Song _ Guru Randhawa, Dhvani Bhanushali _ DirectorGifty _ Bhushan Ku.mp3"],
        ["ishq ka raja", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Ishq Ka Raja - Addy Nagar (Official Video)- Hamsar Hayat - New Hindi Songs 2019.mp3"],
        ["patlamaya devam", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Isyan Tetick - Patlamaya Devam (Remix) [Official Video].mp3"],
        ["mi gente", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\J Balvin, Willy William - Mi Gente (Official Video).mp3"],
        ["jaadugar", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Jaadugar _ Paradox _ Hustle 2.0_256k.mp3"],
        ["what's poppin", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Jack Harlow - WHATS POPPIN feat. Dababy, Tory Lanez, & Lil Wayne [Official Video.mp3"],
        ["jag ghoomeya", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Jag Ghoomeya - Full Song _ Sultan _ Salman Khan _ Anushka Sharma _ Rahat, Vishal.mp3"],
        ["jaguar", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Jaguar _ Muzical Doctorz Sukhe Feat Bohemia _ Latest Punjabi Song 2015 _ Speed R.mp3"],
        ["jalega", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\JALEGA - Young Stunners _ Talhah Yunus _ Talha Anjum _ Prod. By Jokhay (Official.mp3"],
        ["janam janam", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Janam Janam � Dilwale _ Shah Rukh Khan _ Kajol _ Pritam _ SRK _ Kajol _ Lyric Vi.mp3"],
        ["savage love", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Jason Derulo - Savage Love (Lyrics).mp3"],
        ["swalla", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Jason Derulo - Swalla (feat. Nicki Minaj & Ty Dolla $ign) (Official Music Video).mp3"],
        ["wiggle", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Jason Derulo - 'Wiggle' feat. Snoop Dogg (Official Music Video).mp3"],
        ["infinity", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Jaymes Young - Infinity (Visualizer).mp3"],
        ["jee karda marjane aaj", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Jee Karda (Official Full Song) _ Badlapur _ Varun Dhawan & Yami Gautam.mp3"],
        ["jeena jeena", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Jeena Jeena (Audio Song) _ Badlapur _ Varun Dhawan, Yami Gautam & Nawazuddin Sid.mp3"],
        ["jeene laga hoon", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Jeene Laga Hoon Lyrical - Ramaiya Vastavaiya _ Girish Kumar, Shruti Haasan _ Ati.mp3"],
        ["don't get much better", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Jeremih,Sage The Gemini & Ty Dolla $ign - Don't Get Much Better (The Fate of the.mp3"],
        ["so wrong", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Jordan Knows - So Wrong (ft. Thekidszn & Brandon ThaKidd).mp3"],
        ["wassup", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Jordan Knows - WASSUP_ (ft. thekidszn, LXST, & Tommy Ice) [Lyrics].mp3"],
        ["judaai", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Judaai (Audio Song) _ Badlapur _ Varun Dhawan, Yami Gautam & Nawazuddin Siddiqui.mp3"],
        ["bandit", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Juice WRLD - Bandit ft. NBA Youngboy (Directed by Cole Bennett).mp3"],
        ["conversations", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Juice WRLD - Conversations (Official Audio)_256k.mp3"],
        ["lucid dreams", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Juice WRLD - Lucid Dreams (Directed by Cole Bennett).mp3"],
        ["robbery", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Juice WRLD - Robbery (Directed by Cole Bennett).mp3"],
        ["wishing well", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Juice WRLD - Wishing Well (Official Music Video)_256k.mp3"],
        ["smile", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Juice WRLD & The Weeknd - Smile (Official Video)_256k.mp3"],
        ["baby", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Justin Bieber - Baby ft. Ludacris.mp3"],
        ["intentions", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Justin Bieber - Intentions (Official Video (Short Version)) ft. Quavo.mp3"],
        ["never say never", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Justin Bieber - Never Say Never ft. Jaden_256k.mp3"],
        ["yummy", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Justin Bieber - Yummy (Official Video).mp3"],
        ["lonely", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Justin Bieber & benny blanco - Lonely (Official Music Video).mp3"],
        ["such a whore", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\JVLA - Such a Whore (Stellular Remix).mp3"],
        ["kaabil", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Kaabil Hoon Song (Audio) Kaabil _ Hrithik Roshan, Yami Gautam _ Jubin Nautiy_256k.mp3"],
        ["kabhi jo badal barse", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Kabhi Jo Badal Barse - Lofi _ (Slowed + Reverb) _ Jackpot _ Arijit Singh _ M_256k.mp3"],
        ["kala chashma", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Kala Chashma _ Baar Baar Dekho _ Sidharth M Katrina K _ Prem & Hardeep ft Badsha.mp3"],
        ["kalla sohna nai", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\KALLA SOHNA NAI - Neha Kakkar _ Asim Riaz & Himanshi Khurana _ Babbu _ Rajat Nag.mp3"],
        ["kamaal", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Kamaal Song _ Uchana Amit _ ft. _ Badshah _ Alina _ New Hindi Song _ Punjabi Son.mp3"],
        ["havena", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Kamal Raja - Havana [OFFICIAL MUSIC VIDEO].mp3"],
        ["trouble", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Kamal Raja - TROUBLE  [ Official Music Video 2017 ].mp3"],
        ["kanta bai", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Kanta Bai - Tony Kakkar _ Karishma Sharma (From 'Sangeetkaar').mp3"],
        ["tony montana", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\KARMA X KR$NA - TONY MONTANA  (OFFICIAL MUSIC VIDEO) _ KALAMKAAR_256k.mp3"],
        ["good life", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Kehlani & G-Eazy - Good Life (from The Fate of the Furious- The Album) [Official.mp3"],
        ["gali gali", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\KGF- Gali Gali Video Song _ Neha Kakkar _ Mouni Roy _ Tanishk Bagchi _ Rashmi Vi.mp3"],
        ["khatta flow", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Khatta Flow - Seedhe Maut ft KR$NA_256k.mp3"],
        ["kheech meri photo", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Kheech Meri Photo Full Video Song _ Sanam Teri Kasam.mp3"],
        ["khyaal rakhya kar", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\KHYAAL RAKHYA KAR - Asim Riaz & Himanshi Khurana _ Preetinder _ Anshul Garg _ La.mp3"],
        ["can we kiss", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Kina - Can We Kiss Forever_ (Lyrics) ft. Adriana Proenza.mp3"],
        ["tu aake dekhle", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\King - Tu Aake Dekhle _ The Carnival _ The Last Ride _ Prod. by Shahbeatz _ Late.mp3"],
        ["levantate", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\KLTR - Levantate Official Music Video (NFS Heat)_256k.mp3"],
        ["koka", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Koka _ Khandaani Shafakhana _ Sonakshi Sinha, Badshah,Varun S _  Tanishk B, Jasb.mp3"],
        ["kolaveri di mashup", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Kolaveri Di x Industry Baby(Sush & Yohan Mashup).mp3"],
        ["kolkata", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Kolkata _ Full Video Song _ PRAKTAN _ Anupam Roy _ Shreya Ghoshal _ Prosenjit & .mp3"],
        ["patata", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Konfuz � ?????? (Mood video).mp3"],
        ["been a while", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\KR$NA - Been a While feat. Talha Anjum _ Prod. Umair _ Time Will Tell EP_256k.mp3"],
        ["blowing up", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\KR$NA - Blowing Up _ Official Music Video_256k.mp3"],
        ["fall off", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\KR$NA - Fall Off (Extended) _ Official Music Video.mp3"],
        ["i guess", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\KR$NA - I Guess _ Official Music Video_256k.mp3"],
        ["joota japani", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\KR$NA - Joota Japani _ Official Music Video_256k.mp3"],
        ["kaha tak", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\KR$NA - Kaha Tak _ Visualiser _ Prod. Jokhay and Umair _ Time Will Tell EP_256k.mp3"],
        ["lil bunty", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\KR$NA - Lil Bunty _ Official Music Video (Prod. Flamboy)_256k.mp3"],
        ["machayenge four", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\KR$NA - Machayenge 4 _ Official Music Video (Prod. Pendo46)_256k.mp3"],
        ["makasam", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\KR$NA - MAKASAM _ KALAMKAAR_256k.mp3"],
        ["na hai time", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\KR$NA - Na Hai Time _ Official Music Video.mp3"],
        ["not gonna lie", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\KR$NA - NGL feat. Talhah Yunus _ Prod. Umair and Rovalio _ Time Will Tell EP_256k.mp3"],
        ["no cap", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\KR$NA - NO CAP (OFFICIAL VIDEO) _ KALAMKAAR_256k.mp3"],
        ["say my name", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\KR$NA - SAY MY NAME _ HINDI VERSION _ KALAMKAAR.mp3"],
        ["seedha makeover", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\KR$NA - SEEDHA MAKEOVER _ KALAMKAAR.mp3"],
        ["untitled", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\KR$NA - UNTITLED (FULL VIDEO) _ KALAMKAAR.mp3"],
        ["roll up", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\KR$NA ft. Badshah - Roll Up _ Official Music Video.mp3"],
        ["10 pe 10", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\KR$NA Ft. French The Kid - 10 PE 10 _ Official Music Video _ _256k.mp3"],
        ["villain", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\KR$NA Ft. Karma & IKKA - Villain _ Official Video.mp3"],
        ["saza-e-maut", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\KR$NA Ft. RAFTAAR  - Saza-E-Maut _ Official Music Video _ (Indian Drill)_256k.mp3"],
        ["living legend", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\KR$NA Ft. Rashmeet Kaur - Living Legend _ Official Music Video.mp3"],
        ["hola amigo", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\KR$NA ft. Seedhe Maut - Hola Amigo _ Official Music Video_256k.mp3"],
        ["saath ya khilaaf", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\KR$NA X RAFTAAR - SAATH YA KHILAAF _ KALAMKAAR.mp3"],
        ["kuch karne ka", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Kuch Karne Ka (feat. Karan Kanchan).mp3"],
        ["la la la", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\La La La - Neha Kakkar ft. Arjun Kanungo _ Bilal Saeed _ Desi Music Factory.mp3"],
        ["labon ko", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Labon Ko - Pritam, KK (Bhool Bhulaiyaa).mp3"],
        ["laga reh", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\LAGA REH - Young Stunners _ Talha Anjum _ Talhah Yunus _ Prod. Jokhay (Official .mp3"],
        ["lamborghini", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Lamborghini Video _ Jai Mummy Di l I Sunny S, Sonnalli S l Neha Kakkar, Jassie G.mp3"],
        ["lehanga", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Lehanga - Jass Manak (Official Video) Satti Dhillon _ Latest Punjabi Songs _ GK..mp3"],
        ["leja re", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Leja Re  _ Dhvani Bhanushali _ Tanishk Bagchi _ Rashmi Virag _Radhika Rao_ Vinay.mp3"],
        ["let me down slowly mashup", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Let Me Down Slowly x Main Dhoondne Ko Zamaane Mein (Gravero Mashup) _ Full Versi.mp3"],
        ["people", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Libianca - People (Official Video)_256k.mp3"],
        ["freaky friday", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Lil Dicky  - Freaky Friday feat. Chris Brown (Official Music Video).mp3"],
        ["earth", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Lil Dicky - Earth (Official Music Video).mp3"],
        ["holiday", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Lil Nas X - HOLIDAY (Official Video).mp3"],
        ["industry baby", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Lil Nas X - Industry Baby (Lyrics) ft. Jack Harlow.mp3"],
        ["montero", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Lil Nas X - MONTERO (Call Me By Your Name) (Lyrics).mp3"],
        ["old town road", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Lil Nas X - Old Town Road (Official Video) ft. Billy Ray Cyrus.mp3"],
        ["panini", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Lil Nas X - Panini (Official Video).mp3"],
        ["ransom", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Lil Tecca feat. Juice WRLD - Ransom (Official Audio).mp3"],
        ["go off", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Lil Uzi Vert, Quavo & Travis Scott - Go Off (from The Fate of the Furious- The A.mp3"],
        ["mamacita", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Lil Yachty � Mamacita (feat. Rico Nasty) [The Fate of the Furious- The Album] (O.mp3"],
        ["numb", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Linkin Park -  Numb (Lyrics)_256k.mp3"],
        ["in the end", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Linkin Park - In The End (Mellen Gi & Tommee Profitt Remix).mp3"],
        ["money", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\LISA - MONEY (Lyrics)_256k.mp3"],
        ["fearless", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Lost Sky - Fearless pt. II (feat. Chris Linton) [Music Video Edit].mp3"],
        ["bengali love mashup", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Love Mashup _ Shiekh Sadi _ Hasan S. Iqbal_256k.mp3"],
        ["love mashup 2018", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\LOVE MASHUP 2018 - Hindi Romantic Songs _ Best Of Bollywood Songs 2017.mp3"],
        ["love mashup 2019", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Love Mashup 2019 to 2020 _ Bollywood Love Songs?? _ (8D Rokes)  @VDJ Jakaria.mp3"],
        ["punjabi love mashup 2020", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Love Mashup 2020 _ Hindi vs Punjabi Mashup _ Dj Sunny Singh UK _ Valentine's Mas.mp3"],
        ["love nwantiti remix", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\love nwantiti (feat. Dj Yo! & AX'EL) (Remix).mp3"],
        ["love yourself", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Love Yourself - Justin Bieber [ Lyrics ].mp3"],
        ["ludo", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Ludo - Tony Kakkar ft. Young Desi _ Latest Hindi Song 2018.mp3"],
        ["despacito", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Luis Fonsi - Despacito ft. Daddy Yankee.mp3"],
        ["duniyaa", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Luka Chuppi- Duniyaa Full Video Song _ Kartik Aaryan Kriti Sanon _ Akhil _ Dhvan.mp3"],
        ["lut gaye", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\LUT GAYE LYRICS - JUBIN NAUTIYAL _ Emraan H, Yukti T _ Tanishk B _ Aankh Uthi Mo.mp3"],
        ["ghungroo", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Lyrical _ Ghungroo Full Song _ War _ Hrithik, Vaani, Arijit Singh, Shilpa _ Vish.mp3"],
        ["aao raja", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Lyrical- Aao Raja - Gabbar Is Back _ Chitrangada Singh _ Yo Yo Honey Singh & Neh.mp3"],
        ["chammak challo", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Lyrical- Chammak Challo _ Ra One _ ShahRukh Khan _ Kareena Kapoor.mp3"],
        ["coca cola", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\LYRICAL- COCA COLA _ Luka Chuppi _ Kartik A, Kriti S _ Tanishk B  Neha Kakkar To.mp3"],
        ["crazy habibi", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\LYRICAL- Crazy Habibi Vs Decent Munda-Arjun Patiala _ Guru, Sunny L, Diljit D ,V.mp3"],
        ["daaru wargi", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Lyrical- Daaru Wargi _ WHY CHEAT INDIA _ Emraan Hashmi _Guru Randhawa _ Shreya D.mp3"],
        ["desi kalakaar", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\LYRICAL- Desi Kalakaar Full Song with LYRICS _ Yo Yo Honey Singh _ Sonakshi Sinh.mp3"],
        ["khuda jaane", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Lyrical- Khuda Jaane Song with Lyrics _ Bachna Ae Haseeno _ Anvita Dutt Guptan _.mp3"],
        ["photo", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\LYRICAL- Photo Song _ Luka Chuppi _ Kartik Aaryan, Kriti Sanon _Karan S _Goldboy.mp3"],
        ["pyaar tenu karda gabru", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\LYRICAL- Pyaar Tenu Karda Gabru _ Shubh Mangal Zyada Saavdhan _ Ayushmann K Jeet.mp3"],
        ["dildara", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Lyrical Video- Dildara Song _ Ra.One _ ShahRukh Khan, Kareena Kapoor.mp3"],
        ["skrrt karenge", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\LYRICS - SKRRT KARENGE - EMIWAY BANTAI FT MEME MACHINE _ FULL SONG.mp3"],
        ["teri maa cha henge four", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\MACHAYENGE 4_256k.mp3"],
        ["marmalade", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\MACKLEMORE FEAT LIL YACHTY - MARMALADE (OFFICIAL MUSIC VIDEO).mp3"],
        ["pretty girl", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Maggie Lindemann - Pretty Girl (Cheat Codes x CADE Remix) [Official Video].mp3"],
        ["main hoon hero tera", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\'Main Hoon Hero Tera' VIDEO Song - Salman Khan _ Amaal Mallik _ Hero _ T-Series.mp3"],
        ["main tera boyfriend", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Main Tera Boyfriend Song _ Raabta _ Arijit S _ Neha K Meet Bros _ Sushant Singh .mp3"],
        ["main toh aag laga dunga paani mai", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Main To Aag Laga Dunga Paani Mai Emiway Official Video- Swaalina Young Galib Off.mp3"],
        ["cold water", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Major Lazer - Cold Water (feat. Justin Bieber & M�) (Official Dance Video).mp3"],
        ["lean on", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Major Lazer & DJ Snake - Lean On (feat. M�) (Official Music Video).mp3"],
        ["que calor", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Major Lazer, J Balvin - Que Calor (Official Video) ft. El Alfa.mp3"],
        ["mala mia", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Maluma - Mala M�a (Official Music Video).mp3"],
        ["manali trance", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Manali Trance _ Yo Yo Honey Singh & Neha Kakkar _ The Shaukeens _ Lisa Haydon _ .mp3"],
        ["bangla folk mashup", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Manike Mage Hithe X Tomar Ghore X Hrid Majhare X Ranga Mati (Bangla Folk Mashup).mp3"],
        ["manjha", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\MANJHA - Aayush Sharma & Saiee M Manjrekar _ Vishal Mishra _ Riyaz Aly _ Anshul .mp3"],
        ["manma emotion jaage", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Manma Emotion Jaage - Dilwale _ Varun Dhawan _ Kriti Sanon _ Party Anthem of 201.mp3"],
        ["mantoiyat", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\MANTOIYAT _ 18+ _ Ft. Raftaar and Nawazuddin Siddiqui _ Manto.mp3"],
        ["animals", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Maroon 5 - Animals (Official Music Video).mp3"],
        ["don't wanna know", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Maroon 5 - Don't Wanna Know (Lyrics) ft. Kendrick Lamar.mp3"],
        ["girls like you", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Maroon 5 - Girls Like You ft. Cardi B.mp3"],
        ["memories", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Maroon 5 - Memories (Official Video).mp3"],
        ["can't leave you alone", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Maroon 5, Juice WRLD - Can't Leave You Alone (Music Video).mp3"],
        ["friends", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Marshmello & Anne-Marie - FRIENDS (Music Video) _OFFICIAL FRIENDZONE ANTHEM_.mp3"],
        ["happier", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Marshmello ft. Bastille - Happier (Official Lyric Video).mp3"],
        ["biba", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Marshmello x Pritam - BIBA feat. Shirley Setia & Shah Rukh Khan (Official Music .mp3"],
        ["animal", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Martin Garrix - Animals (Official Video).mp3"],
        ["in the name of love", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Martin Garrix & Bebe Rexha - In The Name Of Love (Official Video).mp3"],
        ["bad boy", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Marwa Loud - Bad Boy (Clip Officiel).mp3"],
        ["masakali two point o", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Masakali 2.0 _ A R Rahman _ Sidharth Malhotra,Tara Sutaria _ Tulsi Kumar, Sachet.mp3"],
        ["astronaut in the ocean", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Masked Wolf - Astronaut in the Ocean.mp3"],
        ["mast magan", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Mast magan [Slowed+Reverb]- Arijit Singh _ Textaudio Lyrics.mp3"],
        ["bum bum tam tam", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\MC Fioti - Bum Bum Tam Tam (KondZilla).mp3"],
        ["abusadamente", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\MC Gustta e MC DG - Abusadamente (KondZilla).mp3"],
        ["amin", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\MC ST?N - AMIN _ TADIPAAR _ 2K20.mp3"],
        ["shana bann", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\MC ST?N - SHANA BANN (Official Video) _ 2022 __256k.mp3"],
        ["tadipaar", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\MC ST?N - TADIPAAR _ OFFICIAL MUSIC VIDEO _ 2K20.mp3"],
        ["savage", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Megan Thee Stallion - Savage [Lyric Video].mp3"],
        ["play date", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Melanie Martinez - Play Date (Official Audio).mp3"],
        ["mera bhola hai bhandari", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Mera Bhola Hai Bhandari Kare Nandi Ki Sawari Full Song Lyrics Video @Shiv @Bhole.mp3"],
        ["superhero", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Metro Boomin & Future - Superhero (Heroes & Villains) [Official Music Video]_256k.mp3"],
        ["milon hobe kotodin e", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Milon Hobe Kotodin e (Moner Manush) _ ???? ????? _ Folk Song _ Anirban Sur_256k.mp3"],
        ["akhiyaan", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\MITRAZ - Akhiyaan (Official Music Video)_256k.mp3"],
        ["kosandra", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Miyagi & Andy Panda - Kosandra (Official Audio).mp3"],
        ["fake love", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Mo Vlogs ft Narins Beauty  - Fake Love (Official Music Video) 2019a.mp3"],
        ["we living life", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\MONEY KICKS - WE LIVING LIFE (MUSIC VIDEO) ft DYLER, RAFTAAR, FAT JOE, S1 & DESI.mp3"],
        ["montero brown munde mashup", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Montero x Brown Munde Mashup (Sush & Yohan).mp3"],
        ["morni", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\MORNI (Official Video) _ SUNANDA SHARMA _ JAANI _ SUKH-E _ ARVINDR KHAIRA _ New .mp3"],
        ["move", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Move _ Raftaar _ Mr Nair _ Saurabh Lokhande.mp3"],
        ["move your lakk", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Move Your Lakk Video Song _ Noor _ Sonakshi Sinha & Diljit Dosanjh, Badshah _ T-.mp3"],
        ["mummy nu pasand", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\MUMMY NU PASAND Full Video _ Jai Mummy Di l Sunny S, Sonnalli S lJaani, Sunanda .mp3"],
        ["mungda", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Mungda _ Full Song _ ?????? _Total Dhamaal _ Sonakshi_ Jyotica _ Shaan _Subhro _.mp3"],
        ["muqabla", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Muqabla - Street Dancer 3D _A.R. Rahman, Prabhudeva, Varun D, Shraddha K, Tanish.mp3"],
        ["naach meri jaan", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Naach Meri Jaan - Lyric Video_ Salman Khan _ Sohail Khan _ Pritam _ Tubelight.mp3"],
        ["naach meri rani", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Naach Meri Rani- Guru Randhawa Feat. Nora Fatehi _ Tanishk Bagchi _ Nikhita Gand.mp3"],
        ["naagin jaisa kamar hila", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\NAAGIN JAISI KAMAR HILA - TONY KAKKAR FT. Elnaaz Norouzi _ Sangeetkaar _ Latest .mp3"],
        ["naah goriye", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Naah Goriye -Bala _ Ayushmann Khurrana _ Harrdy Sandhu _ Swasti Mehul _B Praak _.mp3"],
        ["nachdi phira", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Nachdi Phira - Full Audio _ Secret Superstar _ Aamir Khan _ Zaira Wasim _ Amit T.mp3"],
        ["najaa", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Najaa (Lyrical) _ Sooryavanshi _ Akshay Kumar, Katrina K, Rohit Shetty, Tanishk,.mp3"],
        ["namo namo", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Namo Namo - Lyrical _ Kedarnath _ Sushant Rajput _ Sara Ali Khan _ Amit Trivedi .mp3"],
        ["tere naal nachna", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Nawabzaade-TERE NAAL NACHNA Lyrical Feat. Athiya Shetty _ Badshah, Sunanda S _ R.mp3"],
        ["nazar lag jayegi", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\NAZAR LAG JAYEGI Video Song _ Millind Gaba, Kamal Raja _ Shabby _ Hindi Songs 20.mp3"],
        ["fight back", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\NEFFEX - Fight Back [Official Video] No.37_256k.mp3"],
        ["grateful", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\NEFFEX - Grateful [Copyright Free] No.54_256k.mp3"],
        ["never give up", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\NEFFEX - Never Give Up ? [Copyright Free] No.27_256k.mp3"],
        ["play dead", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\NEFFEX - Play Dead ?? [Copyright-Free]_256k.mp3"],
        ["rumors", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\NEFFEX - Rumors (Lyrics)_256k.mp3"],
        ["take me back", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\NEFFEX - Take Me Back ?? [Copyright-Free] No.146_256k.mp3"],
        ["nesha", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Nesha _ Arman Alif _ Composed By Chondrobindu _ Official Music Video _ New Song .mp3"],
        ["the search", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\NF - The Search.mp3"],
        ["high school", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Nicki Minaj - High School (Lyrics) ft. Lil Wayne.mp3"],
        ["x", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Nicky Jam x J. Balvin - X (EQUIS) _ Video Oficial _ Prod. Afro Bros & Jeon.mp3"],
        ["elefante", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\NK - ELEFANTE (Official Video).mp3"],
        ["no competition", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\No Competition - Jass Manak Ft DIVINE (Full Video) Satti Dhillon _ New Songs _ G.mp3"],
        ["no lie", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\No lie, Feel your eyes, they all over me _ Sean Paul - No Lie ft. Dua Lipa  (Lyr.mp3"],
        ["no love", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\No Love (Official Audio) - Shubh _ thiarajxtt_256k.mp3"],
        ["no make up", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\No Make Up - Bilal Saeed Ft. Bohemia _ Bloodline Music _ Official Music Video.mp3"],
        ["no one", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\NO ONE (Official Video) - @SuperManikk & @OfficialBhagat  _ 2023_256k.mp3"],
        ["bass rani", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Nucleya - BASS Rani - Laung Gawacha feat. Avneet Khurmi.mp3"],
        ["o saathi", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\O Saathi Lyrical Video _ Baaghi 2 _ Tiger Shroff _ Disha Patani _ Arko _ Ahmed K.mp3"],
        ["obnimi", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Obnimi (Remix).mp3"],
        ["humnava mere", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Official Video- Humnava Mere Song _ Jubin Nautiyal _ Manoj Muntashir _ Rocky - S.mp3"],
        ["nikle currant", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Official Video- Nikle Currant Song _ Jassi Gill _ Neha Kakkar _ Sukh-E Muzical D.mp3"],
        ["oh humsafar", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Oh Humsafar Song _ Neha Kakkar Himansh Kohli _ Tony Kakkar _ Bhushan Kumar _ Man.mp3"],
        ["oh nanana", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Oh Nanana - Bonde R300 (KondZilla) _ Official Music Video.mp3"],
        ["one bottle down", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\'One Bottle Down' Full Song with LYRICS _ Yo Yo Honey Singh _ T-SERIES.mp3"],
        ["oporadhi", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Oporadhi _ Ankur Mahamud Feat Arman Alif _ Bangla New Song 2018 _ Official Video.mp3"],
        ["cuba isla bella", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Orishas - Cuba Isla Bella (Official Video).mp3"],
        ["over the moon", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Oso feat. Eric Bellinger - Over the Moon (Official Video).mp3"],
        ["bilionera", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Otilia - Bilionera (official video).mp3"],
        ["pablo", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\PABLO _ OFFICIAL MUSIC VIDEO _ CHAMPAGNE TALK _ KING_256k.mp3"],
        ["parindey", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\PARINDEY (OFFICIAL) _ SUMIT GOSWAMI _ SHANKY GOSWAMI _ New Haryanvi Songs Haryan.mp3"],
        ["pasoori", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Pasoori - Ali Sethi (Lyrics)  Lyrics Cloud_256k.mp3"],
        ["patola", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Patola (Full Song) Guru Randhawa _ Bohemia _ T-Series.mp3"],
        ["pham", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Pham - Movements (Lyrics) ft. Yung Fusion.mp3"],
        ["phir mohabbat", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\PHIR MOHABBAT SONG (LYRICS) _ARIJIT SINGH, MOHAMED, SAIM_ MITHOON, SAYEED Q_ EMR.mp3"],
        ["pinto", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Pinto �Wahin� & DJ Ricky Luna - La Habana (feat. El Taiger) (The Fate of the Fur.mp3"],
        ["mueve la cintura", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Pitbull ft. Tito El Bambino & Guru Randhawa - Mueve La Cintura (Official Video).mp3"],
        ["horses", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\PnB Rock, Kodak Black & A Boogie � Horses (Fast & Furious).mp3"],
        ["better now", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Post Malone - Better Now (Lyrics).mp3"],
        ["psycho", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Post Malone - Psycho ft. Ty Dolla $ign.mp3"],
        ["post malone rockstar", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Post Malone - rockstar ft. 21 Savage.mp3"],
        ["sunflower", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Post Malone, Swae Lee - Sunflower (Spider-Man- Into the Spider-Verse).mp3"],
        ["death bed", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Powfu - Death Bed (Lyrics) ft. beabadoobee _ don't stay awake for too long.mp3"],
        ["prada", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Prada - Jass Manak (Official Video) Satti Dhillon _ Latest Punjabi Song 2018 _ G.mp3"],
        ["proper patolaa", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Proper Patola - Official Video _ Namaste England _ Arjun _ Parineeti _ Badshah _.mp3"],
        ["gangnam style", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\PSY - GANGNAM STYLE(?????) M-V.mp3"],
        ["psycho saiyaan", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Psycho Saiyaan _ Saaho _ Prabhas, Shraddha Kapoor _ Tanishk Bagchi, Dhvani Bhanu.mp3"],
        ["punjabi dance mashup", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Punjabi Dance Smashup 2018 _ Dj Pops _ Sunix Thakor.mp3"],
        ["punjabi love mashup 2020", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Punjabi Love Mashup 2020 _ Harnish Official _ Naresh Parmar _ Latest Punjabi Mas.mp3"],
        ["punjabi mashup dj remix", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Punjabi Mashup (Remix By Dj Yogii).mp3"],
        ["punjabi pop mashup 2019", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Punjabi POP MASHUP 2019 _ Best Punjabi Pop Song Mashup _ DEBB _ VDJ Jakaria.mp3"],
        ["purpose rap", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\PURPOSE RAP - Young Stunners _ PepsiCo _ Talha Anjum _ Talhah Yunus (Prod by. Jo.mp3"],
        ["quarantine", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\QUARANTINE - Young Stunners _ Talha Anjum x Talhah Yunus x KR$NA (Official M_256k.mp3"],
        ["raataan lambiyan", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Raataan Lambiyan - Lyric Video_Shershaah_Sidharth � Kiara_Tanishk B._Jubin_Asees.mp3"],
        ["raashsh", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\RAFTAAR x BADSHAH -  RAASHAH (Explicit Warning) _ Hard Drive Vol. 1 _ Official V_256k.mp3"],
        ["naacjne ka shaunq", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Raftaar x Brodha V - Naachne Ka Shaunq.mp3"],
        ["no china", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\RAFTAAR x KR$NA - NO CHINA (Explicit Warning) Hard Drive Vol. 1 _ Official Visua_256k.mp3"],
        ["woh raat", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\RAFTAAR X KR$NA _ WOH RAAT _ Official Video_256k.mp3"],
        ["f16", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\RAFTAAR x SIKANDER KAHLON - F16 (Explicit Warning) Hard Drive Vol. 1 _ Official _256k.mp3"],
        ["wahran", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Randall - Wahran (Un Official Video).mp3"],
        ["rapper mashup", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\RAPPER MASHUP _ HONEY SINGH _ BADSHAH _ RAFTAAR _ SUKH-E - DJ DEVIL DUBAI.mp3"],
        ["lola", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Rauf & Faik -  Lola (Official audio).mp3"],
        ["tam", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Rauf & Faik -  ???, ??? ?? ? ????? (Official audio).mp3"],
        ["is this happiness", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Rauf & Faik   ??? ?? ???????_ (Official Audio).mp3"],
        ["australia", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Rauf & Faik - Australia (Lyric Video).mp3"],
        ["delete", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Rauf & Faik - Delete (Lyric video).mp3"],
        ["goodbye", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Rauf & Faik - Goodbye (Lyric video).mp3"],
        ["money money", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Rauf & Faik - MONEY MONEY (Official audio).mp3"],
        ["ramadan", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Rauf & Faik - Ramadan.mp3"],
        ["rubicon", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Rauf & Faik � Rubicon (Official video).mp3"],
        ["wonderful", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Rauf & Faik - wonderful (Official Audio).mp3"],
        ["april", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Rauf & Faik - ?????? (ft. ???????).mp3"],
        ["botcan", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Rauf & Faik - ?????? (Lyric video).mp3"],
        ["money and happiness", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Rauf & Faik - ?????? ? ??????? (Lyric) [???????? ?????, 2020].mp3"],
        ["childhood", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Rauf & Faik - ??????? (Official video).mp3"],
        ["sunset and dawn", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Rauf & Faik - ????? ? ??????? (lyric video).mp3"],
        ["carnival", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Rauf & Faik - ???????? (Official audio).mp3"],
        ["lullaby", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Rauf & Faik - ??????????? (Official Video).mp3"],
        ["my", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Rauf & Faik - ??? (Official audio).mp3"],
        ["airplane", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Rauf & Faik - ??????? (ft.???????) (Mood video).mp3"],
        ["scandals", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Rauf & Faik - ???????? (Official audio).mp3"],
        ["guess where i am", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\RAUF & FAIK - ?????? ??? ?_ (mood video).mp3"],
        ["gone with the winds", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Rauf & Faik - ????????? ??????? (Official audio).mp3"],
        ["school birch acoustic", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Rauf & Faik - ?????, ??????? (Acoustic).mp3"],
        ["school birch", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Rauf & Faik - ?????, ??????? (Video).mp3"],
        ["i love you for a long time", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Rauf & Faik - ? ????? ???? ????? (Official Audio).mp3"],
        ["between the lines", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Rauf & Faik feat. Octavian - ????? ?????.mp3"],
        ["you are not with me", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Rauf & Faik feat. Toxi$ - ???? ??? ?? ???? (Lyric video).mp3"],
        ["sleep peacefully country", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Rauf & Faik, Bahh Tee   ???????? ????????? ??????(Audio).mp3"],
        ["memories rauf and faik", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Rauf & Faik, Dyce - Memories_256k.mp3"],
        ["if you feel sad", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Rauf & Faik, NILETTO - ???? ???? ????? ??????? (video).mp3"],
        ["five minutes", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Rauf Faik - 5 ????? (Official audio).mp3"],
        ["ego", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Rauf Faik - EGO (Official Audio).mp3"],
        ["lonely", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Rauf Faik - lonely (ft.Foreign Vill).mp3"],
        ["my pain my pain", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Rauf Faik - my pain my pain.mp3"],
        ["ola", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Rauf Faik - OLA (ft.?????? N.B).mp3"],
        ["evenings", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Rauf Faik - ?????? (Official video).mp3"],
        ["where is my beloved", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Rauf Faik - ??? ??? ??????? (Official audio).mp3"],
        ["blue eyes rauf and faik", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Rauf Faik - ??????? ????? (Official audio).mp3"],
        ["because of you", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Rauf Faik - ??-?? ????.mp3"],
        ["you love and you don't love", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Rauf Faik - ?????? ? ?? ??????.mp3"],
        ["mama", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Rauf Faik - ???? (Official audio).mp3"],
        ["not so beautiful", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Rauf Faik - ?? ??? ???????.mp3"],
        ["tell me how you love me", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Rauf Faik - ????? ??? ??? ?? ?????? ???? (Official audio).mp3"],
        ["sun", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Rauf Faik - ??????.mp3"],
        ["what is love", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Rauf Faik - ??? ????? ??????_.mp3"],
        ["i love you", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Rauf Faik - ? ????? ???? (Official Video).mp3"],
        ["i am fire and you are water", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Rauf Faik - ? ????? ?? ???? (Official audio).mp3"],
        ["calm down", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Rema - Calm Down (Lyrics)_256k.mp3"],
        ["ringtone", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\RINGTONE - Preetinder _ Jannat Zubair & Siddharth Nigam _ Rajat Nagpal _ Vicky S.mp3"],
        ["chalo chalein", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Ritviz - Chalo Chalein feat. Seedhe Maut [Official Music Video].mp3"],
        ["liggi", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Ritviz - Liggi [Official Music Video].mp3"],
        ["thandi hawa", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Ritviz - Thandi Hawa [Official Music Video].mp3"],
        ["down below", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Roddy Ricch - Down Below [Official Music Video] (Dir. by JMP).mp3"],
        ["the box", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Roddy Ricch - The Box [Official Music Video].mp3"],
        ["bugatti riding", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Rolipso - Bugatti Ridin' (Music Video).mp3"],
        ["tkn", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\ROSAL�A & Travis Scott - TKN (Official Video).mp3"],
        ["bikhra", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Rovalio & Abdul Hannan - Bikhra (Official Music Video)_256k.mp3"],
        ["roses remix", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\SAINt JHN - Roses (Imanbek Remix) (Official Music Video).mp3"],
        ["saiyaan ji", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Saiyaan Ji ? Yo Yo Honey Singh, Neha Kakkar_Nushrratt Bharuccha_  Lil G, Hommie .mp3"],
        ["unholy", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Sam Smith - Unholy ft. Kim Petras_256k.mp3"],
        ["same beef", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Same Beef Song _ BOHEMIA _ Ft. _ Sidhu Moose Wala _ Byg Byrd _ New Punjabi Songs_256k.mp3"],
        ["sanam teri kasam", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Sanam Teri Kasam (Title Song) _ Full Audio _ Harshvardhan, Mawra _ Himesh Resham.mp3"],
        ["sandal", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\SANDAL (Official Video) SUNANDA SHARMA _ Sukh-E _ JAANI _ Latest Punjabi Songs 2.mp3"],
        ["kar har maidaan fateh", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Sanju- KAR HAR MAIDAAN FATEH Full Video Song _ Ranbir Kapoor _ Rajkumar Hira_256k.mp3"],
        ["sanu kehndi", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Sanu Kehndi _ Kesari _ Akshay Kumar & Parineeti Chopra _ Romy & Brijesh Shan_256k.mp3"],
        ["temperature", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Sean Paul - Temperature (Lyrics)_256k.mp3"],
        ["nanchaku", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Seedhe Maut - 'Nanchaku' ft MC ST?N _ Azadi Records_256k.mp3"],
        ["satya", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Satya_256k.mp3"],
        ["safari", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Serena - Safari (Official Video).mp3"],
        ["hislerim", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Serhat Durmus - Hislerim (ft. Zerrin).mp3"],
        ["la calin", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Serhat Durmus - La C�lin.mp3"],
        ["how bad do you want it", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Sevyn Streeter - How Bad Do You Want It (Official Video).mp3"],
        ["don't forgive me", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Shah Rule � Don�t Forgive Me ft. DIVINE _ Prod. by Stunnah Beatz _ Official Audi.mp3"],
        ["nahi hai woh", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Shah Rule - Nahi Hai Woh ft. MC Altaf and Raftaar _ Prod. by Stunnah Beatz _ Off_256k.mp3"],
        ["baby i love you", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\SHAMI, Rauf & Faik - ??????? I love you (Video).mp3"],
        ["way back home", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\SHAUN feat. Conor Maynard - Way Back Home (Lyrics) Sam Feldt Edit.mp3"],
        ["something big", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Shawn Mendes - Something Big (Audio).mp3"],
        ["senorita", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Shawn Mendes, Camila Cabello - Se�orita (Lyrics).mp3"],
        ["she move it like", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\She Move It Like - Official Video _ Badshah _ Warina Hussain _ ONE Album.mp3"],
        ["baller", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Shubh - Baller (Official Music Video)_256k.mp3"],
        ["cheques", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Shubh - Cheques (Official Music Video)_256k.mp3"],
        ["dior", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Shubh - Dior (Official Music Video)_256k.mp3"],
        ["elevated", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Shubh - Elevated (Official Music Video)_256k.mp3"],
        ["safety off", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Shubh - Safety Off (Official Music Video)_256k.mp3"],
        ["still rollin", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Shubh - Still Rollin (Official Music Video)_256k.mp3"],
        ["cheap thrills", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Sia - Cheap Thrills (Lyric Video) ft. Sean Paul.mp3"],
        ["unstoppable", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Sia - Unstoppable (Lyrics)a.mp3"],
        ["rolling and rolling and rolling", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Sickick - Rollin x Rollin x Rollin (Masked Wolf Remix).mp3"],
        ["talking to the moon", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Sickick - Talking to the Moon (Bruno Mars Remix).mp3"],
        ["mera na", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\SIDHU MOOSE WALA - Mera Na (Official Video) Feat. Burna Boy & Steel Banglez _256k.mp3"],
        ["aankh marey", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\SIMMBA- Aankh Marey _ Ranveer Singh, Sara Ali Khan _ Tanishk Bagchi, Mika, Neha .mp3"],
        ["vroom vroom", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Simranjeet Singh - Vroom Vroom feat Badshah _ Latest Punjabi Song 2015.mp3"],
        ["last one standing", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Skylar Grey, Polo G, Mozzy, Eminem - Last One Standing (Lyric Video).mp3"],
        ["slowly slowly", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\SLOWLY SLOWLY _ Guru Randhawa ft. Pitbull _ Bhushan Kumar _ DJ Shadow, Blackout,.mp3"],
        ["snapchat story", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Snapchat Story - Bilal Saeed ft. Romee Khan.mp3"],
        ["sniper", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Sniper _ Muzical Doctorz Sukhe Feat Raftaar _ Latest Punjabi Song 2014 _ Speed R.mp3"],
        ["so high", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\So High _ Official Music Video _ Sidhu Moose Wala ft. BYG BYRD _ Humble Music_256k.mp3"],
        ["soch na sake", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Soch Na Sake FULL VIDEO SONG _ AIRLIFT _ Akshay Kumar, Nimrat Kaur _ Arijit Sing.mp3"],
        ["sorry", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Sorry Song - Neha Kakkar & Maninder Buttar _ Babbu _ MixSingh _ Latest Punjabi S.mp3"],
        ["spaceship", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Spaceship - AP Dhillon (Official Video) Gurinder Gill _ AP Dhillon New Song_256k.mp3"],
        ["sixteen shots", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Stefflon Don - 16 Shots (Official Video).mp3"],
        ["stunner", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\STUNNER - Infinix _ Aima Baig _ Young Stunners _ Infinix NOTE 11.mp3"],
        ["cradles", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Sub Urban - Cradles [OFFICIAL MUSIC VIDEO].mp3"],
        ["suit", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Suit Full Video Song _ Guru Randhawa Feat. Arjun _ T-Series.mp3"],
        ["sultan", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Sultan Title Song _ Salman Khan, Anushka Sharma _ Sukhwinder Singh, Shadab F_256k.mp3"],
        ["sun saathiya", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Sun Saathiya Full Video _ Disney's ABCD 2 _ Varun Dhawan , Shraddha Kapoor _ Sac.mp3"],
        ["sunn raha hai na tu", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Sunn Raha Hai Na Tu Aashiqui 2 Full Song With Lyrics _ Aditya Roy Kapur, Shraddh.mp3"],
        ["surma surma", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\SURMA SURMA- Guru Randhawa Feat. Jay Sean _ Larissa Bonesi, Vee, DirectorGifty _.mp3"],
        ["swag se swagat", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Swag Se Swagat Song _ Tiger Zinda Hai _ Salman Khan _ Katrina Kaif _ Vishal Dadl.mp3"],
        ["tadipaar three rap megamix", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\TADIPAAR ? - SUSH & YOHAN RAP MEGAMIX (Pt. 3).mp3"],
        ["tera chehra", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Tera Chehra Full Video Song _ Sanam Teri Kasam.mp3"],
        ["tera ghata", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Tera Ghata _ Lyrical Video _ Gajendra Verma Ft. Karishma Sharma _ Vikram Singh.mp3"],
        ["tera hone laga hoon", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Tera Hone Laga Hoon Lyrical Video _ Ajab Prem Ki Ghazab Kahani _ Atif Aslam _ Ra.mp3"],
        ["tera mera viah", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Tera Mera Viah - Jass Manak _ KV Dhillon Marriage _ Davy.mp3"],
        ["tera yaar hoon main", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\TERA YAAR HOON MAIN _ (8D AUdio) _ Arjit Singh _ AMC.mp3"],
        ["tere sang yaara", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Tere Sang Yaara - Full Audio _ Rustom _ Akshay Kumar & Ileana D'cruz _ Arko Ft. .mp3"],
        ["teri meri kahaani", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Teri Meri Kahaani - Arijit Singh _ Gabbar Is Back _ Akshay Kumar & Kareena Kapoo.mp3"],
        ["teri mitti", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Teri Mitti - Kesari _ Akshay Kumar & Parineeti Chopra _ Arko _ B Praak _ Manoj M.mp3"],
        ["jalebi baby", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Tesher - Jalebi Baby (Official Lyric Video).mp3"],
        ["dzanum", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\TEYA DORA - D�ANUM (JUZNI VETAR- NA GRANICI - OFFICIAL SOUNDTRACK)_256k.mp3"],
        ["closer", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\The Chainsmokers - Closer (Lyrics) ft. Halsey.mp3"],
        ["the humma song", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\The Humma Song � OK Jaanu _ Shraddha Kapoor _ Aditya Roy Kapur _ A.R. Rahman, Ba.mp3"],
        ["stay", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\The Kid LAROI, Justin Bieber - STAY (Official Video).mp3"],
        ["the love mashup of arijit and atif", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\The Love Mashup - Atif Aslam & Arijit Singh 2018 _ By DJ RHN ROHAN _ Is this lov.mp3"],
        ["kina chir", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\The PropheC - Kina Chir _ Official Video _ Latest Punjabi Songs_256k.mp3"],
        ["unstoppable the score", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\The Score - Unstoppable (Lyric Video).mp3"],
        ["hall of fame", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\The Script - Hall Of Fame (Lyrics)_256k.mp3"],
        ["the wakhra song", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\The Wakhra Song -Lyrical _ Judgementall Hai Kya _Kangana R & Rajkummar R_Navv In.mp3"],
        ["blinding lights", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\The Weeknd - Blinding Lights (Official Audio).mp3"],
        ["starboy", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\The Weeknd - Starboy ft. Daft Punk (Official Video).mp3"],
        ["chosen", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\thekidszn - chosen (Official Lyric Video).mp3"],
        ["goat", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\THEKIDSZN - GOAT (Official Video).mp3"],
        ["hills", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Thekidszn - Hills (Official Lyric Video) w- Bangers Only.mp3"],
        ["leave me alone", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Thekidszn - Leave Me Alone (Dir. By @shotbyhaddawi).mp3"],
        ["ride for me", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\THEKIDSZN - RIDE FOR ME (Official Music Video).mp3"],
        ["the business", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Ti�sto - The Business (Official Music Video).mp3"],
        ["till i collapse", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Till I Collapse_256k.mp3"],
        ["tip tip", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Tip Tip Lyrical- Sooryavanshi _ Akshay Kumar, Katrina Kaif _ Udit N, Alka Y, Tan.mp3"],
        ["tokyo drift", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Tokyo Drift - Teriyaki Boyz [ MUSIC VIDEO ] HD_256k.mp3"],
        ["too good at goodbyes", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Too Good At Goodbyes - Sam Smith (Lyrics).mp3"],
        ["highest in the room", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Travis Scott - HIGHEST IN THE ROOM (Official Music Video).mp3"],
        ["sicko mode", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Travis Scott - SICKO MODE ft. Drake.mp3"],
        ["goosebumps", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Travis Scott, HVME - Goosebumps (Remix - Official Audio).mp3"],
        ["falling", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Trevor Daniel - Falling (Official Music Video).mp3"],
        ["tum hi ho", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Tum Hi Ho Lyrics with full song-Aashiqui 2 movie song.mp3"],
        ["bad boy trapmix", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Tungevaag, Raaban  - Bad Boy (Official Video).mp3"],
        ["i won", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Ty Dolla $ign, Jack Harlow & 24kGoldn - I Won (Official Music Video) [from F9 - .mp3"],
        ["all the smoke", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Tyla Yaweh - All the Smoke (Official Music Video) ft. Gunna, Wiz Khalifa.mp3"],
        ["stunting on you", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Tyla Yaweh - Stuntin' On You (Official Music Video) ft. DaBaby.mp3"],
        ["tommy lee", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Tyla Yaweh - Tommy Lee (Official Music Video) ft. Post Malone.mp3"],
        ["urvashi", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Urvashi Lyrcial _ Shahid Kapoor _ Kiara Advani _ Yo Yo Honey Singh _ Bhushan Kum.mp3"],
        ["vaaste", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Vaaste Song- Dhvani Bhanushali, Tanishk Bagchi _ Nikhil D _ Bhushan Kumar _ Radh.mp3"],
        ["ve maahi", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Ve Maahi _ Kesari _ Akshay Kumar & Parineeti Chopra _ Arijit Singh & Asees Kaur .mp3"],
        ["astronomia", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Vicetone & Tony Igy - Astronomia.mp3"],
        ["diamonds", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Vidya Vox - Diamonds (ft. Arjun) (Official Video).mp3"],
        ["vidya vox remix", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Vidya vox song - let me love you _ tum hi ho.mp3"],
        ["chidiya", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Vilen - Chidiya (Official Lyrical Video).mp3"],
        ["ek raat", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Vilen - Ek Raat (Official Video)_256k.mp3"],
        ["waalian", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Waalian - Harnoor ~ LOFI FLIP _ Punjabi Lofi _ Aesthetic LOFI and Chill Vibes _ .mp3"],
        ["mortals", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Warriyo - Mortals (feat. Laura Brehm) [NCS Release]_256k.mp3"],
        ["we rollin", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\We Rollin (Official Audio) - Shubh_256k.mp3"],
        ["what if", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\What If (I Told You I Like You).mp3"],
        ["why", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\WHY - Young Stunners _ Talha Anjum _ Talhah Yunus _ Prod. by Jokhay (Official Au.mp3"],
        ["why not meri jaan", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Why Not Meri Jaan _ Ft. Young Stunners.mp3"],
        ["with you", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\With You - AP Dhillon (Official Music Video)_256k.mp3"],
        ["see you again", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Wiz Khalifa - See You Again ft. Charlie Puth [Official Video] Furious 7 Soundtra.mp3"],
        ["echo", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Xcho - ?? ? ? (Tik Tok Remix) (Car Video)_256k.mp3"],
        ["hope", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\XXXTENTACION - Hope.mp3"],
        ["moonlight", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\XXXTENTACION - MOONLIGHT (OFFICIAL MUSIC VIDEO).mp3"],
        ["sad", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\XXXTENTACION - SAD!.mp3"],
        ["party party remix", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\yally - Party Party (TikTok Remix) Lyrics _ if you see us in the club well b_256k.mp3"],
        ["loca", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Yo Yo Honey Singh - LOCA (Official Video) _ Bhushan Kumar _ New Song 2020 _ T-Se.mp3"],
        ["makhna", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Yo Yo Honey Singh - MAKHNA (Lyrics) .mp3"],
        ["young shahrukh", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Young Shahrukh - Official Video _ Tesher _ Latest Viral Song.mp3"],
        ["gang up", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Young Thug, 2 Chainz, Wiz Khalifa & PnB Rock � Gang Up (The Fate of the Furious-.mp3"],
        ["otg beethoven remix", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Yung Donny - OTG (ON THE GANG)(if beethoven was black remix).mp3"],
        ["lush life", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Zara Larsson - Lush Life (Lyrics).mp3"],
        ["zara zara bahekta hai", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Zara Zara Bahekta Hai _ JalRaj _ RHTDM _ Male Version _ Latest Hindi Cover 2020.mp3"],
        ["dusk till dawn", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\ZAYN & Sia - Dusk Till Dawn (Lyrics).mp3"],
        ["zinda", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\Zinda Lyric Video - Bhaag Milkha Bhaag_Farhan Akhtar_Siddharth Mahadevan_Pra_256k.mp3"],
        ["nisa", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\???.mp3"],
        ["bolo", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\???? (PENOMECO) -  'BOLO (Feat. YDG)' MV_256k.mp3"],
        ["arms around you", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\XXXTENTACION & Lil Pump - Arms Around You (Lyrics) Ft. Maluma & Swae Lee.mp3"],
        ["everyone dies in their nightmares and astahghfirullah remix", r"E:\My Vibeful Playlist Songs & Vids\My Realme X3 Songs Playlist\XXXTENTACION x MC STAN -  Everybody Dies In Their Nightmares, Astaghfirullah (Mu.mp3"]]

    def launch_application(app_query):
        for app_name, app_path in applications:
            if app_name.lower() in app_query.lower():
                try:
                    say(f"Opening {app_name}, Sir! ...")
                    os.startfile(app_path)
                    return True
                except FileNotFoundError:
                    say(f"Sorry, I couldn't find the application: {app_name}")
                    return True
        for app_name, app_path in store_apps.items():
            if app_name.lower() in app_query.lower():
                try:
                    say(f"Opening {app_name}, Sir! ...")
                    os.startfile(f"shell:AppsFolder\\{app_path}")
                    return True
                except FileNotFoundError:
                    say(f"Sorry, I couldn't find the application: {app_name}")
                    return True
        return False

    while True:
        if input_mode == "voice":
            query = takeVoiceCommand()
        else:
            query = takeTextCommand()

        if query is None or query == "":  # If no valid input detected, wait for further input
            continue

        handled = False  # Flag to track if the command was recognized

        # Handle control commands
        if handle_control_commands(query):
            handled = True

        # Check for memory-related commands first
        if handle_memory(query):
            handled = True

        # Memory recall when explicitly asked
        if "what do you know" in query.lower():
            announce_memory_on_request()
            handled = True

        # Change style command
        if "change style to" in query.lower():
            style = query.lower().replace("change style to", "").strip()
            change_style(style)
            handled = True

        # Provides for Current & Forecast Weather Report
        if "current weather" in query:
            say("Please say the city name for current weather.")
            city = takeVoiceCommand()
            if city:
                current = get_current_weather(city)
                if isinstance(current, dict):
                    report = (f"Current weather in {current['location']} as reported at {current['reported_at']} is: "
                              f"Temperature {current['temperature']} degrees Celsius, {current['weather']}, "
                              f"humidity {current['humidity']} percent, and wind speed {current['wind_speed']} meters per second.")
                    say(report)
                    print(report)
                else:
                    say(current)
                    print(current)
            else:
                say("No city detected. Please try again.")
            handled = True

        elif "forecast" in query:
            say("Please say the city name for the forecast.")
            city = takeVoiceCommand()
            if city:
                forecast = get_forecast(city)
                if isinstance(forecast, list) and forecast:
                    report = f"5-Day Forecast for {city}:\n"
                    for entry in forecast:
                        report += (
                            f"At {entry['date_time']}, temperature will be {entry['temperature']} degrees Celsius "
                            f"with {entry['weather']}.\n")
                    say(report)
                    print(report)
                else:
                    say(forecast)
                    print(forecast)
            else:
                say("No city detected. Please try again.")
            handled = True

        elif "latest news updates" in query.lower():
            say("Please specify a topic for news, or say 'general' for top headlines.")
            topic = takeVoiceCommand().lower()
            if topic == "general" or topic == "":
                news_report = get_current_news()
            else:
                news_report = get_current_news(topic)
            say(news_report)
            print(news_report)
            handled = True

        # Handling site commands
        sites = [["Youtube", "https://www.youtube.com/"],
            ["Wikipedia", "https://www.wikipedia.org/"],
            ["Google", "https://www.google.com/"],
            ["Facebook", "https://www.facebook.com/"],
            ["Instagram", "https://www.instagram.com/"],
            ["Twitter", "https://www.twitter.com/"],
            ["Gmail","https://mail.google.com/mail/u/0/#inbox"],
            ["Bethesda","https://bethesda.net/en/dashboard"],
            ["Nexus Mods", "https://www.nexusmods.com/"],
            ["DAAD", "https://www.daad.de/en/"],
            ["Ed X", "https://www.edx.org/learn/test-prep/the-university-of-queensland-ielts-academic-test-preparation"],
            ["IELTS Online Test", "https://ieltsonlinetests.com/"],
            ["Codeforce", "https://codeforces.com/"],
            ["Asus","https://www.asus.com/"],
            ["Bandlab", "https://www.bandlab.com/?lang=en"],
            ["Boat India", "https://www.boat-lifestyle.com/?utm_source=google&utm_medium=cpc&utm_source=google&utm_medium=cpc&utm_campaign=14156783432&gad_source=1&gclid=Cj0KCQjw-e6-BhDmARIsAOxxlxUJ3vA64p5KIiP8zuLWYMVPaB4DbQ26UDQAhTUtZNSjwxvE7pBT5NsaAiB9EALw_wcB"],
            ["Duolingo", "https://www.duolingo.com/learn"],
            ["Electronic Arts", "https://www.ea.com/"],
            ["Euro Pass", "https://europass.europa.eu/en"],
            ["Geeks For Geeks", "https://www.geeksforgeeks.org/"],
            ["LeetCode", "https://leetcode.com/explore/"],
            ["Logitech", "https://www.logitech.com/en-in/my-account.html"],
            ["MD Computers", "https://mdcomputers.in/?route=common/home"],
            ["Riot Games", "https://www.riotgames.com/en"],
            ["Rockstar Games", "https://www.rockstargames.com/"],
            ["Ookla Speed Test", "https://www.speedtest.net/"],
            ["Cosmic Byte", "https://www.thecosmicbyte.com/"],
            ["TLauncher", "https://tlauncher.org/en/"],
            ["Uber", "https://www.uber.com/in/en/rider-home/?_csid=KyD6V3vVrL7OQN-fU74WbA&state=zXLU6mvQNt-Hqd3xBwNsJ36076FmzyUcDUrY0MZlbzA%3D"],
            ["Urban Company", "https://www.urbancompany.com/kolkata?screen=stf_stfd32"],
            ["Zomato", "https://www.zomato.com/"],
            ["Swiggy", "https://www.swiggy.com/restaurants"],
            ["Lenskart", "https://www.lenskart.com/"],
            ["LinkedIn", "https://www.linkedin.com/"],
            ["Reddit", "https://www.reddit.com/"],
            ["Amazon", "https://www.amazon.com/"],
            ["Flipkart", "https://www.flipkart.com/"],
            ["GitHub", "https://www.github.com/"],
            ["Stack Overflow", "https://stackoverflow.com/"],
            ["Netflix", "https://www.netflix.com/"],
            ["Prime Video", "https://www.primevideo.com/"],
            ["Hotstar", "https://www.hotstar.com/"],
            ["Zee5", "https://www.zee5.com/"],
            ["Spotify", "https://www.spotify.com/"],
            ["SoundCloud", "https://www.soundcloud.com/"],
            ["Coursera", "https://www.coursera.org/"],
            ["Udemy", "https://www.udemy.com/"],
            ["Khan Academy", "https://www.khanacademy.org/"],
            ["Medium", "https://www.medium.com/"],
            ["Quora", "https://www.quora.com/"],
            ["BBC News", "https://www.bbc.com/news"],
            ["CNN", "https://edition.cnn.com/"],
            ["The Hindu", "https://www.thehindu.com/"],
            ["NDTV", "https://www.ndtv.com/"],
            ["Tech Crunch", "https://techcrunch.com/"],
            ["The Verge", "https://www.theverge.com/"],
            ["eBay", "https://www.ebay.com/"],
            ["AliExpress", "https://www.aliexpress.com/"],
            ["Udacity", "https://www.udacity.com/"],
            ["Code Academy", "https://www.codecademy.com/"],
            ["HackerRank", "https://www.hackerrank.com/"],
            ["Let Code", "https://leetcode.com/"],
            ["Bitbucket", "https://bitbucket.org/"],
            ["Dev.to", "https://dev.to/"],
            ["Stack Exchange", "https://stackexchange.com/"],
            ["BBC Sport", "https://www.bbc.com/sport"],
            ["ESPN", "https://www.espn.com/"],
            ["Fox Sports", "https://www.foxsports.com/"],
            ["FIFA", "https://www.fifa.com/"],
            ["NBA", "https://www.nba.com/"],
            ["IMDb", "https://www.imdb.com/"],
            ["Rotten Tomatoes", "https://www.rottentomatoes.com/"],
            ["Goodreads", "https://www.goodreads.com/"],
            ["Archive.org", "https://archive.org/"],
            ["Pixabay", "https://www.pixabay.com/"],
            ["Pixels", "https://www.pexels.com/"],
            ["Unsplash", "https://unsplash.com/"],
            ["Canva", "https://www.canva.com/"],
            ["Dribble", "https://dribbble.com/"],
            ["Behance", "https://www.behance.net/"],
            ["WordPress", "https://wordpress.com/"],
            ["Wix", "https://www.wix.com/"],
            ["Squarespace", "https://www.squarespace.com/"],
            ["Grammarly", "https://www.grammarly.com/"],
            ["Discord", "https://discord.com/"],
            ["Slack", "https://slack.com/"],
            ["Trilo", "https://trello.com/"],
            ["Notion", "https://www.notion.so/"],
            ["Asana", "https://asana.com/"],
            ["Zoom", "https://zoom.us/"],
            ["Microsoft Teams", "https://teams.microsoft.com/"],
            ["Meet", "https://meet.google.com/"],
            ["Skype", "https://www.skype.com/"],
            ["Dropbox", "https://www.dropbox.com/"],
            ["G Drive", "https://drive.google.com/"],
            ["OneDrive", "https://onedrive.live.com/"],
            ["Box", "https://www.box.com/"],
            ["We Transfer", "https://wetransfer.com/"],
            ["WhatsApp Web", "https://web.whatsapp.com/"],
            ["Telegram Web", "https://web.telegram.org/"],
            ["Signal", "https://signal.org/"],
            ["Pinterest", "https://in.pinterest.com/"],
            ["DeepMind", "https://deepmind.com/"],
            ["NVIDIA", "https://www.nvidia.com/"],
            ["TensorFlow", "https://www.tensorflow.org/"],
            ["Kaggle", "https://www.kaggle.com/"],
            ["Hugging Face", "https://huggingface.co/"],
            ["IBM Watson", "https://www.ibm.com/watson/"],
            ["G AI", "https://ai.google/"],
            ["MIT Open Course War", "https://ocw.mit.edu/"],
            ["edX", "https://www.edx.org/"],
            ["Class Central", "https://www.classcentral.com/"],
            ["Future Learn", "https://www.futurelearn.com/"],
            ["Skill share", "https://www.skillshare.com/"],
            ["Plural sight", "https://www.pluralsight.com/"],
            ["Linked Learning", "https://www.linkedin.com/learning/"],
            ["Replit", "https://replit.com/"],
            ["Code Sandbox", "https://codesandbox.io/"],
            ["GitPod", "https://www.gitpod.io/"],
            ["Vercel", "https://vercel.com/"],
            ["Netlify", "https://www.netlify.com/"],
            ["Heroku", "https://www.heroku.com/"],
            ["Render", "https://render.com/"],
            ["Firebase", "https://firebase.google.com/"],
            ["Supabase", "https://supabase.com/"],
            ["Deno", "https://deno.land/"],
            ["Astro", "https://astro.build/"],
            ["Tailwind CSS", "https://tailwindcss.com/"],
            ["Bootstrap", "https://getbootstrap.com/"],
            ["Material UI", "https://mui.com/"],
            ["Ant Design", "https://ant.design/"],
            ["Next.js", "https://nextjs.org/"],
            ["Remix", "https://remix.run/"],
            ["Svelte", "https://svelte.dev/"],
            ["Vue.js", "https://vuejs.org/"],
            ["Nuxt", "https://nuxt.com/"],
            ["Laravel", "https://laravel.com/"],
            ["Django", "https://www.djangoproject.com/"],
            ["FastAPI", "https://fastapi.tiangolo.com/"],
            ["Flask", "https://flask.palletsprojects.com/"],
            ["Node.js", "https://nodejs.org/"],
            ["Express.js", "https://expressjs.com/"],
            ["Spring Boot", "https://spring.io/projects/spring-boot"],
            ["Docker", "https://www.docker.com/"],
            ["Kubernetes", "https://kubernetes.io/"],
            ["Ansible", "https://www.ansible.com/"],
            ["Terraform", "https://www.terraform.io/"],
            ["DigitalOcean", "https://www.digitalocean.com/"],
            ["Linode", "https://www.linode.com/"],
            ["Vultr", "https://www.vultr.com/"],
            ["ProtonMail", "https://proton.me/mail"],
            ["Tutanota", "https://tutanota.com/"],
            ["Zoho Mail", "https://www.zoho.com/mail/"],
            ["Posteo", "https://posteo.de/"],
            ["The Weather Channel", "https://weather.com/"],
            ["AccuWeather", "https://www.accuweather.com/"],
            ["Wunderground", "https://www.wunderground.com/"],
            ["DuckDuckGo", "https://duckduckgo.com/"],
            ["Brave Search", "https://search.brave.com/"],
            ["Startpage", "https://www.startpage.com/"],
            ["Ecosia", "https://www.ecosia.org/"],
            ["Cloud flare", "https://www.cloudflare.com/"],
            ["Pingdom", "https://www.pingdom.com/"],
            ["UptimeRobot", "https://uptimerobot.com/"],
            ["Gravit Designer", "https://www.designer.io/"],
            ["Affinity Designer", "https://affinity.serif.com/en-us/designer/"],
            ["Procreate", "https://procreate.art/"],
            ["Photopea", "https://www.photopea.com/"],
            ["Krita", "https://krita.org/en/"],
            ["Blender", "https://www.blender.org/"],
            ["Unity", "https://unity.com/"],
            ["Unreal Engine", "https://www.unrealengine.com/"],
            ["Raspberry Pi", "https://www.raspberrypi.com/"],
            ["Arduino", "https://www.arduino.cc/"],
            ["Adafruit", "https://www.adafruit.com/"],
            ["SparkFun", "https://www.sparkfun.com/"],
            ["LibreOffice", "https://www.libreoffice.org/"],
            ["Apache OpenOffice", "https://www.openoffice.org/"],
            ["OnlyOffice", "https://www.onlyoffice.com/"],
            ["Notepad Plus Plus", "https://notepad-plus-plus.org/"],
            ["Obsidian", "https://obsidian.md/"],
            ["Roam Research", "https://roamresearch.com/"],
            ["Craft Docs", "https://www.craft.do/"],
            ["Milanote", "https://milanote.com/"],
            ["Airbnb Experiences", "https://www.airbnb.com/s/experiences"],
            ["Viator", "https://www.viator.com/"],
            ["GetYourGuide", "https://www.getyourguide.com/"],
            ["Ticketmaster", "https://www.ticketmaster.com/"],
            ["Eventbrite", "https://www.eventbrite.com/"],
            ["AllTrails", "https://www.alltrails.com/"],
            ["Strava", "https://www.strava.com/"],
            ["Garmin Connect", "https://connect.garmin.com/"],
            ["Zwift", "https://www.zwift.com/"],
            ["Coursera for Business", "https://www.coursera.org/business"],
            ["Tableau", "https://www.tableau.com/"],
            ["Power BI", "https://powerbi.microsoft.com/"],
            ["DataCamp", "https://www.datacamp.com/"],
            ["Alteryx", "https://www.alteryx.com/"],
            ["GitKraken", "https://www.gitkraken.com/"],
            ["SourceTree", "https://www.sourcetreeapp.com/"],
            ["JIRA", "https://www.atlassian.com/software/jira"],
            ["Confluence", "https://www.atlassian.com/software/confluence"],
            ["Monday.com", "https://monday.com/"],
            ["ClickUp", "https://clickup.com/"],
            ["Lucidchart", "https://www.lucidchart.com/"],
            ["Miro", "https://miro.com/"],
            ["Whiteboard", "https://whiteboard.microsoft.com/"],
            ["Open AI", "https://openai.com/"],
            ["DeviantArt", "https://www.deviantart.com/"],
            ["ArtStation", "https://www.artstation.com/"],
            ["Saatchi Art", "https://www.saatchiart.com/"],
            ["Behance", "https://www.behance.net/"],
            ["Pixiv", "https://www.pixiv.net/"],
            ["Artsy", "https://www.artsy.net/"],
            ["WikiArt", "https://www.wikiart.org/"],
            ["The Met Museum", "https://www.metmuseum.org/"],
            ["Google Arts & Culture", "https://artsandculture.google.com/"],
            ["MoMA", "https://www.moma.org/"],
            ["Autocar", "https://www.autocar.co.uk/"],
            ["Top Gear", "https://www.topgear.com/"],
            ["Car and Driver", "https://www.caranddriver.com/"],
            ["MotorTrend", "https://www.motortrend.com/"],
            ["Edmunds", "https://www.edmunds.com/"],
            ["BikeWale", "https://www.bikewale.com/"],
            ["ZigWheels", "https://www.zigwheels.com/"],
            ["RevZilla", "https://www.revzilla.com/"],
            ["Bikeradar", "https://www.bikeradar.com/"],
            ["Cycle World", "https://www.cycleworld.com/"],
            ["Politico", "https://www.politico.com/"],
            ["The Hill", "https://thehill.com/"],
            ["FiveThirtyEight", "https://fivethirtyeight.com/"],
            ["BBC Politics", "https://www.bbc.com/news/politics"],
            ["CNN Politics", "https://edition.cnn.com/politics"],
            ["Fox News Politics", "https://www.foxnews.com/politics"],
            ["The New York Times Politics", "https://www.nytimes.com/section/politics"],
            ["The Washington Post Politics", "https://www.washingtonpost.com/politics/"],
            ["The Economist", "https://www.economist.com/"],
            ["Foreign Policy", "https://foreignpolicy.com/"],
            ["IMDb", "https://www.imdb.com/"],
            ["Rotten Tomatoes", "https://www.rottentomatoes.com/"],
            ["Letterboxd", "https://letterboxd.com/"],
            ["Metacritic", "https://www.metacritic.com/movie"],
            ["Box Office Mojo", "https://www.boxofficemojo.com/"],
            ["Empire Online", "https://www.empireonline.com/"],
            ["Screen Rant", "https://screenrant.com/"],
            ["The Hollywood Reporter", "https://www.hollywoodreorter.com/"],
            ["Variety", "https://variety.com/"],
            ["IndieWire", "https://www.indiewire.com/"],
            ["TMZ", "https://www.tmz.com/"],
            ["E News", "https://www.eonline.com/"],
            ["People Magazine", "https://people.com/"],
            ["US Weekly", "https://www.usmagazine.com/"],
            ["Entertainment Weekly", "https://ew.com/"],
            ["Just Jared", "https://www.justjared.com/"],
            ["Hollywood Life", "https://hollywoodlife.com/"],
            ["Daily Mail Celebrities", "https://www.dailymail.co.uk/tvshowbiz/index.html"],
            ["Page Six", "https://pagesix.com/"],
            ["The Sun Showbiz", "https://www.thesun.co.uk/tv/"],
            ["TikTok", "https://www.tiktok.com/"],
            ["Snapchat", "https://www.snapchat.com/"],
            ["WeChat", "https://www.wechat.com/"],
            ["Bing", "https://www.bing.com/"],
            ["Yandex", "https://yandex.com/"],
            ["Wolfram Alpha", "https://www.wolframalpha.com/"],
            ["Yahoo Mail", "https://mail.yahoo.com/"],
            ["GMX", "https://www.gmx.com/"],
            ["Zoho Mail", "https://www.zoho.com/mail/"],
            ["Reuters", "https://www.reuters.com/"],
            ["Al Jazeera", "https://www.aljazeera.com/"],
            ["The Guardian", "https://www.theguardian.com/"],
            ["Dailymotion", "https://www.dailymotion.com/"],
            ["Twitch", "https://www.twitch.tv/"],
            ["Apple TV", "https://tv.apple.com/"],
            ["Steam", "https://store.steampowered.com/"],
            ["Epic Games", "https://www.epicgames.com/"],
            ["Xbox", "https://www.xbox.com/"],
            ["W3Schools", "https://www.w3schools.com/"],
            ["MDN Web Docs", "https://developer.mozilla.org/"],
            ["FreeCodeCamp", "https://www.freecodecamp.org/"],
            ["iCloud", "https://www.icloud.com/"],
            ["MEGA", "https://mega.nz/"],
            ["pCloud", "https://www.pcloud.com/"],
            ["Figma", "https://www.figma.com/"],
            ["Adobe Creative Cloud", "https://www.adobe.com/"],
            ["Sketch", "https://www.sketch.com/"],
            ["Brilliant", "https://www.brilliant.org/"],
            ["TED-Ed", "https://ed.ted.com/"],
            ["Coursera for Business", "https://www.coursera.org/business"],
            ["Evernote", "https://www.evernote.com/"],
            ["ClickUp", "https://clickup.com/"],
            ["Toggl", "https://toggl.com/"],
            ["Allrecipes", "https://www.allrecipes.com/"],
            ["Food Network", "https://www.foodnetwork.com/"],
            ["Epicurious", "https://www.epicurious.com/"],
            ["Serious Eats", "https://www.seriouseats.com/"],
            ["Bon App�tit", "https://www.bonappetit.com/"],
            ["Simply Recipes", "https://www.simplyrecipes.com/"],
            ["Smitten Kitchen", "https://smittenkitchen.com/"],
            ["The Kitchn", "https://www.thekitchn.com/"],
            ["Chowhound", "https://www.chowhound.com/"],
            ["Eater", "https://www.eater.com/"],
            ["National Geographic", "https://www.nationalgeographic.com/ "],
            ["Smithsonian Magazine", "https://www.smithsonianmag.com/ "],
            ["The New Yorker", "https://www.newyorker.com/ "],
            ["BBC Culture", "https://www.bbc.com/culture "],
            ["Artforum", "https://www.artforum.com/ "],
            ["Hyperallergic", "https://hyperallergic.com/ "],
            ["The Atlantic", "https://www.theatlantic.com/ "],
            ["Rolling Stone", "https://www.rollingstone.com/ "],
            ["VICE", "https://www.vice.com/ "],
            ["NPR", "https://www.npr.org/"],
            ["BuzzFeed", "https://www.buzzfeed.com/ "],
            ["TMZ", "https://www.tmz.com/ "],
            ["Variety", "https://variety.com/ "],
            ["Entertainment Weekly", "https://ew.com/ "],
            ["Billboard", "https://www.billboard.com/ "],
            ["Hollywood Reporter", "https://www.hollywoodreporter.com/ "],
            ["Pitchfork", "https://pitchfork.com/ "],
            ["Consequence of Sound", "https://consequence.net/ "],
            ["NME", "https://www.nme.com/ "],
            ["Rolling Stone", "https://www.rollingstone.com/"],
            ["Sky Sports", "https://www.skysports.com/ "],
            ["CBS Sports", "https://www.cbssports.com/ "],
            ["NBC Sports", "https://www.nbcsports.com/ "],
            ["Bleacher Report", "https://bleacherreport.com/ "],
            ["Sports Illustrated", "https://www.si.com/ "],
            ["MLB", "https://www.mlb.com/ "],
            ["NFL", "https://www.nfl.com/"],
            ["NHL", "https://www.nhl.com/ "],
            ["Premier League", "https://www.premierleague.com/ "],
            ["La Liga", "https://www.laliga.com/"],
            ["The New York Times", "https://www.nytimes.com/"]]
        for site in sites:
            if f"Open {site[0]}".lower() in query.lower():
                say(f"Opening {site[0]} Sir! ...")
                webbrowser.open(site[1])
                handled = True
                break # Once a site is handled, exit the loop

        # Handling music command
        if not handled and "play the song" in query.lower():
            song_name = query.lower().replace("play the song", "").strip()
            found = False
            for song, song_path in songs:
                if song_name in song.lower():
                    say(f"Playing {song} Sir! ...")
                    os.startfile(song_path)
                    found = True
                    break
            if not found:
                say("Sorry, I couldn't find that song in your library. Do you want to play it online?")
                confirmation = takeVoiceCommand().lower()

                if "yes" in confirmation or "play online" in confirmation:
                    say("On which platform, YouTube or Spotify?")
                    platform = takeVoiceCommand().lower()

                    if "youtube" in platform:
                        play_on_youtube(song_name)
                    elif "spotify" in platform:
                        play_on_spotify(song_name)
                    else:
                        say("I didn't get that. Please say YouTube or Spotify.")
            handled = True

        if not handled and "play" in query.lower():
            song_name = query.lower().replace("play", "").strip()
            if "on youtube" in query.lower():
                song_name = song_name.replace("on youtube", "").strip()
                play_on_youtube(song_name)

            elif "on spotify" in query.lower():
                song_name = song_name.replace("on spotify", "").strip()
                play_on_spotify(song_name)

            else:
                say(f"Sorry, I don't know how to play music on such a platform yet!")
            handled = True

        # Handling movie command
        elif not handled and ("open the movie" in query.lower() or "open the video" in query.lower()):
            movie_name = query.lower().replace("open the movie", "").replace("open the video", "").strip()
            play_local_movie(movie_name)
            handled = True

        # Handling file and folder commands
        elif not handled and "open file" in query.lower() or "open folder" in query.lower():
            if open_file_or_folder(query):
                handled = True

        # Handling time and date commands
        elif not handled and "the time" in query:
            strftime = datetime.datetime.now().strftime("%H:%M:%S")
            say(f"Sir, The Time is {strftime}")
            handled = True

        elif not handled and "the date" in query:
            current_date = datetime.datetime.now()
            formatted_date = current_date.strftime("%A, %B %d, %Y")
            say(f"Sir, The Date is {formatted_date}")
            handled = True

        # Handling application commands
        elif "launch" in query.lower():
            if not launch_application(query):
                say("Sorry, I don't recognize that application.")
            handled = True

        # Handle download requests
        elif not handled and "download" in query.lower():
            if handle_download_command(query):
                handled = True

        # Handle scanning of file to extract information out of it commands
        # Handle file scanning
        elif not handled and "scan file" in query.lower():
            say("Please enter the file path:")
            file_path = input("File Path: ").strip().strip('"')
            scan_file(file_path)
            handled = True

        # Handle direct file path (in quotes)
        elif not handled and query.startswith('"') and query.endswith('"'):
            file_path = query.strip('"')
            scan_file(file_path)
            handled = True

        # Handle follow-up like "give me the details"
        elif not handled and any(word in query.lower() for word in
                 ["extracted_text", "provide me the details", "what's in the file", "summary"]):
            if last_action == "file_scanned" and scanned_file_content:
                say("Here is the extracted content:")
                print(scanned_file_content[:])
            else:
                say("I don't have any scanned file content. Please scan a file first.")
            handled = True

        # Handling file-scanning follow-ups (only when you actually asked about files)
        elif not handled and any(kw in query.lower() for kw in ["details", "about the file", "what's inside", "summarize", "tell me"]):
            handle_followup_command(query)
            handled = True

        # Finally, if we still haven�t handled it, it�s an AI question:
        if not handled:
            print("Chatting...")
            chat(query)

        # say(query)