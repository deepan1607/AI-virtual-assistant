import logging
import threading
import queue
import time
from backend.config import VOICE_RATE, VOICE_VOLUME

logger = logging.getLogger("assistant.voice")

# Initialize TTS Engine
tts_engine = None
tts_lock = threading.Lock()

try:
    import pyttsx3
    # Try to initialize the engine
    tts_engine = pyttsx3.init()
    # Configure speed and volume
    tts_engine.setProperty('rate', VOICE_RATE)
    tts_engine.setProperty('volume', VOICE_VOLUME)
    
    # Try to set a female/default voice if available
    voices = tts_engine.getProperty('voices')
    if voices:
        # Prefer a female voice if present (typically index 1 on Windows)
        if len(voices) > 1:
            tts_engine.setProperty('voice', voices[1].id)
        else:
            tts_engine.setProperty('voice', voices[0].id)
except Exception as e:
    logger.error(f"Failed to initialize pyttsx3 TTS engine: {e}. Running in text-only mode.")
    tts_engine = None

def speak_local(text: str):
    """
    Synthesize speech locally on the host machine.
    Runs synchronously but uses a lock to prevent concurrent calls.
    """
    global tts_engine
    if not tts_engine:
        logger.info(f"[TTS Fallback] Speaking: {text}")
        print(f"Assistant: {text}")
        return

    def _speak():
        with tts_lock:
            try:
                # Re-initialize init if needed (pyttsx3 can sometimes have issues running in background threads)
                engine = pyttsx3.init()
                engine.setProperty('rate', VOICE_RATE)
                engine.setProperty('volume', VOICE_VOLUME)
                voices = engine.getProperty('voices')
                if voices:
                    if len(voices) > 1:
                        engine.setProperty('voice', voices[1].id)
                    else:
                        engine.setProperty('voice', voices[0].id)
                engine.say(text)
                engine.runAndWait()
            except Exception as ex:
                logger.error(f"Error in speak threading: {ex}")

    # Run speak in a thread so it doesn't block the FastAPI request
    t = threading.Thread(target=_speak)
    t.start()


# Speech to Text Configuration
recognizer = None
try:
    import speech_recognition as sr
    recognizer = sr.Recognizer()
except Exception as e:
    logger.error(f"Failed to import SpeechRecognition: {e}. Local STT disabled.")

def listen_local(timeout=5, phrase_time_limit=5) -> str:
    """
    Listen through the host system microphone and return the recognized text.
    Returns empty string if recognition fails.
    """
    global recognizer
    if not recognizer:
        logger.warning("SpeechRecognition not initialized. Cannot listen locally.")
        return ""
        
    import speech_recognition as sr
    try:
        with sr.Microphone() as source:
            logger.info("Listening locally...")
            recognizer.adjust_for_ambient_noise(source, duration=1)
            audio = recognizer.listen(source, timeout=timeout, phrase_time_limit=phrase_time_limit)
            
        logger.info("Recognizing local audio...")
        query = recognizer.recognize_google(audio)
        logger.info(f"Local STT Result: {query}")
        return query
    except sr.WaitTimeoutError:
        logger.info("Listening timed out (no speech detected).")
        return ""
    except sr.UnknownValueError:
        logger.info("Speech could not be understood.")
        return ""
    except sr.RequestError as e:
        logger.error(f"Could not request results from Google Speech Recognition service; {e}")
        return ""
    except Exception as e:
        logger.error(f"General error in local listening: {e}")
        return ""

if __name__ == "__main__":
    # Test local voice
    print("Testing local Text-to-Speech...")
    speak_local("Hello, I am your virtual assistant. Voice system is working.")
    time.sleep(3)
    print("TTS test done.")
