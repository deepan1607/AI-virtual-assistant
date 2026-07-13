import cv2
import os
import json
import numpy as np
import urllib.request
import logging
from pathlib import Path
from backend.config import HAAR_CASCADE_PATH, TRAINER_PATH, FACEDATA_DIR, MODELS_DIR

logger = logging.getLogger("assistant.face_rec")

class FaceRecognizer:
    def __init__(self):
        self.cascade_url = "https://raw.githubusercontent.com/opencv/opencv/master/data/haarcascades/haarcascade_frontalface_default.xml"
        self.ensure_cascade_exists()
        
        # Load the Cascade Classifier
        self.face_cascade = cv2.CascadeClassifier(str(HAAR_CASCADE_PATH))
        if self.face_cascade.empty():
            logger.error(f"Failed to load Haar Cascade from {HAAR_CASCADE_PATH}")

        # Initialize LBPH Face Recognizer
        self.recognizer = None
        self.labels_map = {}  # {id_int: name_str}
        self.load_labels()
        
        try:
            # LBPH Face Recognizer is in opencv-contrib-python
            self.recognizer = cv2.face.LBPHFaceRecognizer_create()
            if TRAINER_PATH.exists() and len(self.labels_map) > 0:
                self.recognizer.read(str(TRAINER_PATH))
                logger.info("Trained face recognizer model loaded successfully.")
            else:
                logger.warning("No trained face model found. Recognition will run as 'Unknown'.")
        except AttributeError:
            logger.error("cv2.face not available. opencv-contrib-python may not be installed. Face recognition is disabled (detection only).")
            self.recognizer = None

    def ensure_cascade_exists(self):
        """Downloads the Haar Cascade XML if it is not present locally."""
        if not HAAR_CASCADE_PATH.exists():
            logger.info(f"Downloading Haar Cascade XML to {HAAR_CASCADE_PATH}...")
            try:
                MODELS_DIR.mkdir(parents=True, exist_ok=True)
                urllib.request.urlretrieve(self.cascade_url, str(HAAR_CASCADE_PATH))
                logger.info("Download complete.")
            except Exception as e:
                logger.error(f"Failed to download cascade XML: {e}")

    def load_labels(self):
        """Loads the mapping of label IDs to user names."""
        labels_json_path = MODELS_DIR / "labels.json"
        if labels_json_path.exists():
            try:
                with open(labels_json_path, 'r') as f:
                    # JSON keys are strings, convert back to ints
                    self.labels_map = {int(k): v for k, v in json.load(f).items()}
                logger.info(f"Loaded labels map: {self.labels_map}")
            except Exception as e:
                logger.error(f"Error loading labels: {e}")
        else:
            self.labels_map = {}

    def save_labels(self):
        """Saves the mapping of label IDs to user names."""
        labels_json_path = MODELS_DIR / "labels.json"
        try:
            with open(labels_json_path, 'w') as f:
                json.dump(self.labels_map, f, indent=4)
            logger.info(f"Saved labels map: {self.labels_map}")
        except Exception as e:
            logger.error(f"Error saving labels: {e}")

    def enroll_user(self, user_name: str, cap_source=0) -> bool:
        """
        Enrolls a new user by capturing 20 images from the camera.
        This is a blocking function meant for CLI testing or dedicated tasks.
        For web, we will capture frames individually.
        """
        user_dir = FACEDATA_DIR / user_name
        user_dir.mkdir(parents=True, exist_ok=True)

        cap = cv2.VideoCapture(cap_source)
        if not cap.isOpened():
            logger.error("Could not open camera for enrollment.")
            return False

        print(f"Enrolling {user_name}. Look at the camera...")
        count = 0
        while count < 20:
            ret, frame = cap.read()
            if not ret:
                break
            
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            faces = self.face_cascade.detectMultiScale(gray, scaleFactor=1.3, minNeighbors=5, minSize=(100, 100))
            
            for (x, y, w, h) in faces:
                count += 1
                face_img = gray[y:y+h, x:x+w]
                # Save face image
                img_path = user_dir / f"{count}.jpg"
                cv2.imwrite(str(img_path), face_img)
                
                # Draw rect
                cv2.rectangle(frame, (x, y), (x+w, y+h), (0, 255, 0), 2)
                cv2.putText(frame, f"Captured {count}/20", (x, y-10), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
                
            cv2.imshow("Enrolling Face", frame)
            if cv2.waitKey(100) & 0xFF == 27:  # ESC to cancel
                break
                
        cap.release()
        cv2.destroyAllWindows()
        
        if count >= 20:
            print("Captured images. Training model...")
            self.train_model()
            return True
        return False

    def train_model(self):
        """Trains the LBPH recognizer on all images in FACEDATA_DIR."""
        if not self.recognizer:
            logger.error("Recognizer not available. Cannot train.")
            return

        faces = []
        ids = []
        
        # Check if we need to assign a new ID to folders
        # Find directories in FACEDATA_DIR
        folders = [f.name for f in FACEDATA_DIR.iterdir() if f.is_dir()]
        
        # Build mapping
        self.load_labels()
        # Find next available ID (start from 1)
        next_id = 1
        if self.labels_map:
            next_id = max(self.labels_map.keys()) + 1
            
        # Re-assign or add missing folders
        for folder in folders:
            # If name is not in mapped values, assign a new ID
            if folder not in self.labels_map.values():
                self.labels_map[next_id] = folder
                next_id += 1
        
        self.save_labels()
        
        # Reverse map for lookup: {name: id}
        name_to_id = {v: k for k, v in self.labels_map.items()}

        for user_folder in FACEDATA_DIR.iterdir():
            if user_folder.is_dir():
                user_name = user_folder.name
                user_id = name_to_id.get(user_name)
                
                if user_id is None:
                    continue
                    
                for img_file in user_folder.iterdir():
                    if img_file.suffix.lower() in ['.jpg', '.jpeg', '.png']:
                        img = cv2.imread(str(img_file), cv2.IMREAD_GRAYSCALE)
                        if img is not None:
                            faces.append(img)
                            ids.append(user_id)

        if len(faces) == 0:
            logger.warning("No face images found for training.")
            return

        try:
            self.recognizer.train(faces, np.array(ids))
            self.recognizer.write(str(TRAINER_PATH))
            logger.info(f"Model trained successfully with {len(faces)} samples. Saved to {TRAINER_PATH}.")
            # Reload recognizer weights
            self.recognizer.read(str(TRAINER_PATH))
        except Exception as e:
            logger.error(f"Error during training: {e}")

    def process_frame(self, frame) -> tuple:
        """
        Processes a raw frame:
        1. Converts to grayscale.
        2. Detects faces.
        3. Identifies recognized users.
        4. Draws bounding box and name tag.
        Returns:
            processed_frame: The frame with overlays drawn.
            recognized_names: A list of names identified in the frame.
        """
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        # Detect faces
        faces = self.face_cascade.detectMultiScale(
            gray, 
            scaleFactor=1.2, 
            minNeighbors=5, 
            minSize=(80, 80)
        )
        
        recognized_names = []
        
        for (x, y, w, h) in faces:
            name = "Unknown"
            confidence_str = ""
            
            if self.recognizer and TRAINER_PATH.exists():
                try:
                    face_roi = gray[y:y+h, x:x+w]
                    # Resize to match standard sizing if needed (LBPH works on arbitrary size but consistency helps)
                    face_id, confidence = self.recognizer.predict(face_roi)
                    
                    # For LBPH, a lower confidence score is better.
                    # Usually, confidence < 80-100 is considered a good match.
                    if confidence < 95:
                        name = self.labels_map.get(face_id, "Unknown")
                        confidence_str = f" ({int(100 - confidence)}%)"
                        recognized_names.append(name)
                except Exception as e:
                    logger.error(f"Error predicting face: {e}")
            
            # Draw premium overlay box
            # Border corners
            cv2.rectangle(frame, (x, y), (x+w, y+h), (255, 0, 150), 2)  # Neon Pink border
            
            # Draw a glassmorphic-style label tag
            # Background panel for name
            label = f"{name}{confidence_str}"
            (w_lbl, h_lbl), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
            cv2.rectangle(frame, (x, y - h_lbl - 15), (x + w_lbl + 10, y), (255, 0, 150), -1) # Fill header
            cv2.putText(frame, label, (x + 5, y - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
            
        return frame, recognized_names

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    rec = FaceRecognizer()
    
    # Test CLI enrollment
    import sys
    if len(sys.argv) > 2 and sys.argv[1] == "--enroll":
        rec.enroll_user(sys.argv[2])
    else:
        # Real-time test window
        cap = cv2.VideoCapture(0)
        print("Starting face recognition test. Press 'ESC' to exit.")
        while True:
            ret, frame = cap.read()
            if not ret:
                break
            
            proc_frame, names = rec.process_frame(frame)
            if names:
                print(f"Recognized: {names}")
                
            cv2.imshow("Face Recognition Test", proc_frame)
            if cv2.waitKey(1) & 0xFF == 27:
                break
        cap.release()
        cv2.destroyAllWindows()
