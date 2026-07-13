import sys
import os
import subprocess
import time
import webbrowser
import logging
from pathlib import Path

# Setup logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger("assistant.startup")

def check_dependencies():
    """Checks if key dependencies are installed, installs them if missing."""
    required = [
        "fastapi", "uvicorn", "opencv-python", "opencv-contrib-python", 
        "pyttsx3", "SpeechRecognition", "psutil", "pyautogui", "google-genai"
    ]
    
    missing = []
    for pkg in required:
        try:
            if pkg == "opencv-python" or pkg == "opencv-contrib-python":
                import cv2
            elif pkg == "google-genai":
                import google.genai
            elif pkg == "SpeechRecognition":
                import speech_recognition
            else:
                __import__(pkg.replace("-", "_"))
        except ImportError:
            missing.append(pkg)
            
    if missing:
        logger.info(f"Missing dependencies: {missing}. Installing...")
        try:
            subprocess.check_call([sys.executable, "-m", "pip", "install", *missing])
            logger.info("Dependencies installed successfully.")
        except Exception as e:
            logger.error(f"Failed to install dependencies: {e}")
            logger.info("Attempting to run anyway...")

def start_server():
    """Starts the uvicorn server and opens browser."""
    # Ensure frontend directories exist
    BASE_DIR = Path(__file__).resolve().parent
    (BASE_DIR / "data" / "faces").mkdir(parents=True, exist_ok=True)
    (BASE_DIR / "data" / "models").mkdir(parents=True, exist_ok=True)
    (BASE_DIR / "data" / "screenshots").mkdir(parents=True, exist_ok=True)
    
    # Verify Haar Cascade file download
    # Run a quick check inside face_rec to download the XML if it doesn't exist
    sys.path.append(str(BASE_DIR))
    try:
        from backend.face_rec import FaceRecognizer
        logger.info("Initializing Face Recognizer to ensure model files exist...")
        _ = FaceRecognizer()
    except Exception as e:
        logger.error(f"Error checking Haar Cascade: {e}")
        
    logger.info("Starting uvicorn server...")
    
    # Open browser after a small delay to let uvicorn initialize
    def open_browser():
        time.sleep(1.5)
        url = "http://127.0.0.1:8000"
        logger.info(f"Opening browser to {url}...")
        webbrowser.open(url)
        
    import threading
    browser_thread = threading.Thread(target=open_browser)
    browser_thread.daemon = True
    browser_thread.start()
    
    try:
        import uvicorn
        uvicorn.run("backend.app:app", host="127.0.0.1", port=8000, reload=True, reload_dirs=[str(BASE_DIR / "backend")])
    except KeyboardInterrupt:
        logger.info("Server stopped by user.")
    except Exception as e:
        logger.error(f"Server crashed: {e}")

if __name__ == "__main__":
    logger.info("Starting AURA AI Virtual Assistant System...")
    check_dependencies()
    start_server()
