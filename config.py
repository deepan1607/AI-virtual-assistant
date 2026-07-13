import os
from pathlib import Path

# Base Paths
BASE_DIR = Path(__file__).resolve().parent.parent
FACEDATA_DIR = BASE_DIR / "data" / "faces"
MODELS_DIR = BASE_DIR / "data" / "models"
SCREENSHOTS_DIR = BASE_DIR / "data" / "screenshots"

# Create directories if they do not exist
for directory in [FACEDATA_DIR, MODELS_DIR, SCREENSHOTS_DIR]:
    directory.mkdir(parents=True, exist_ok=True)

# Cascade Classifier Path
# We will download or locate the frontal face cascade XML
HAAR_CASCADE_PATH = MODELS_DIR / "haarcascade_frontalface_default.xml"
TRAINER_PATH = MODELS_DIR / "trainer.yml"

# Server Port
PORT = 8000
HOST = "127.0.0.1"

# Gemini API Configurations
# Can be loaded from environment or updated via Web UI
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")

# Voice Config
VOICE_RATE = 175  # Words per minute
VOICE_VOLUME = 1.0  # 0.0 to 1.0
