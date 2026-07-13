import os
import cv2
import json
import base64
import asyncio
import logging
import numpy as np
from typing import Dict, Set, Optional
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from pathlib import Path

# Set up logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger("assistant.app")

from backend.config import PORT, HOST, FACEDATA_DIR, MODELS_DIR, GEMINI_API_KEY
from backend.face_rec import FaceRecognizer
from backend.nlp import process_nlp_query
from backend.voice import speak_local, listen_local
from backend.automation import get_system_telemetry

app = FastAPI(title="AI Virtual Assistant API")

# Initialize face recognizer
face_recognizer = FaceRecognizer()

# Keep track of active WebSockets
active_connections: Set[WebSocket] = set()

# State variables
enrollment_mode = False
enroll_username = ""
enroll_img_count = 0
enroll_captured_faces = []

latest_recognized_user = "Unknown"
last_greeted_user = ""
last_greet_time = 0

class SettingsUpdate(BaseModel):
    gemini_api_key: Optional[str] = None
    voice_rate: Optional[int] = None
    voice_volume: Optional[float] = None

class ChatQuery(BaseModel):
    query: str
    voice_mode: str = "browser"  # "browser" or "backend"

@app.get("/api/config")
async def get_config():
    global GEMINI_API_KEY
    return {
        "gemini_api_key": GEMINI_API_KEY,
        "is_trained": Path(MODELS_DIR / "trainer.yml").exists(),
        "enrolled_users": list(face_recognizer.labels_map.values())
    }

@app.post("/api/config")
async def update_config(settings: SettingsUpdate):
    global GEMINI_API_KEY
    if settings.gemini_api_key is not None:
        GEMINI_API_KEY = settings.gemini_api_key
        # Persist to environment for active session
        os.environ["GEMINI_API_KEY"] = GEMINI_API_KEY
        logger.info("Updated Gemini API Key.")
    return {"status": "success", "message": "Settings updated."}

@app.post("/api/chat")
async def process_chat(chat: ChatQuery):
    global GEMINI_API_KEY
    result = process_nlp_query(chat.query, api_key=GEMINI_API_KEY)
    
    # If backend voice mode is active, make the local host speak
    if chat.voice_mode == "backend":
        speak_local(result["response"])
        
    return result

# Broadcast system telemetry periodically to all connected WebSocket clients
async def telemetry_broadcaster():
    while True:
        if active_connections:
            telemetry_data = get_system_telemetry()
            telemetry_data["latest_recognized_user"] = latest_recognized_user
            message = {
                "type": "telemetry",
                "data": telemetry_data
            }
            # Send to all clients
            for connection in list(active_connections):
                try:
                    await connection.send_text(json.dumps(message))
                except Exception:
                    active_connections.remove(connection)
        await asyncio.sleep(2.0)  # Telemetry broadcast interval

@app.on_event("startup")
async def startup_event():
    # Start the telemetry broadcaster background task
    asyncio.create_task(telemetry_broadcaster())

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    active_connections.add(websocket)
    
    global enrollment_mode, enroll_username, enroll_img_count, enroll_captured_faces
    global latest_recognized_user, last_greeted_user, last_greet_time
    
    logger.info("New WebSocket connection established.")
    
    try:
        while True:
            # Receive text data
            data = await websocket.receive_text()
            message = json.loads(data)
            msg_type = message.get("type")
            
            if msg_type == "frame":
                # Decode image from base64
                img_data = message.get("data")
                if not img_data:
                    continue
                    
                # Format: "data:image/jpeg;base64,..."
                if "," in img_data:
                    img_data = img_data.split(",")[1]
                    
                try:
                    # Convert to numpy array and decode image
                    img_bytes = base64.b64decode(img_data)
                    np_arr = np.frombuffer(img_bytes, dtype=np.uint8)
                    frame = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
                    
                    if frame is None:
                        continue
                        
                    processed_frame = frame.copy()
                    recognized_names = []
                    
                    # 1. ENROLLMENT MODE
                    if enrollment_mode and enroll_username:
                        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                        faces = face_recognizer.face_cascade.detectMultiScale(
                            gray, scaleFactor=1.3, minNeighbors=5, minSize=(100, 100)
                        )
                        
                        # Draw warning boxes
                        for (x, y, w, h) in faces:
                            # Draw box
                            cv2.rectangle(processed_frame, (x, y), (x+w, y+h), (0, 255, 0), 2)
                            
                            # Capture face ROI if we need more images
                            if enroll_img_count < 20:
                                enroll_img_count += 1
                                face_roi = gray[y:y+h, x:x+w]
                                enroll_captured_faces.append((enroll_img_count, face_roi))
                                logger.info(f"Captured enrollment frame {enroll_img_count}/20")
                                
                                # Send status update
                                await websocket.send_text(json.dumps({
                                    "type": "enroll_status",
                                    "status": "capturing",
                                    "count": enroll_img_count,
                                    "message": f"Captured {enroll_img_count}/20 frames."
                                }))
                                
                        # Check if enrollment completed
                        if enroll_img_count >= 20:
                            enrollment_mode = False
                            # Save collected faces
                            user_dir = FACEDATA_DIR / enroll_username
                            user_dir.mkdir(parents=True, exist_ok=True)
                            
                            for f_id, f_roi in enroll_captured_faces:
                                cv2.imwrite(str(user_dir / f"{f_id}.jpg"), f_roi)
                                
                            # Notify client saving and training started
                            await websocket.send_text(json.dumps({
                                "type": "enroll_status",
                                "status": "training",
                                "count": 20,
                                "message": "Frames saved. Training recognizer..."
                            }))
                            
                            # Train model asynchronously
                            face_recognizer.train_model()
                            
                            # Notify complete
                            await websocket.send_text(json.dumps({
                                "type": "enroll_status",
                                "status": "success",
                                "count": 20,
                                "message": f"Face enrollment for {enroll_username} succeeded!"
                            }))
                            
                            # Reset enrollment vars
                            enroll_username = ""
                            enroll_captured_faces = []
                            enroll_img_count = 0
                            
                    # 2. STANDARD RECOGNITION MODE
                    else:
                        processed_frame, recognized_names = face_recognizer.process_frame(frame)
                        
                        if recognized_names:
                            latest_recognized_user = recognized_names[0]
                            # Auto-greeter logic (greet recognized users once every 60 seconds)
                            import time
                            current_time = time.time()
                            if latest_recognized_user != last_greeted_user or (current_time - last_greet_time) > 60:
                                last_greeted_user = latest_recognized_user
                                last_greet_time = current_time
                                greet_msg = f"Hello {latest_recognized_user}! Nice to see you."
                                
                                # Broadcast greeting
                                await websocket.send_text(json.dumps({
                                    "type": "greeting",
                                    "user": latest_recognized_user,
                                    "message": greet_msg
                                }))
                        else:
                            latest_recognized_user = "Unknown"
                            
                    # Encode processed frame back to JPEG base64
                    _, buffer = cv2.imencode('.jpg', processed_frame)
                    encoded_img = base64.b64encode(buffer).decode('utf-8')
                    
                    # Stream processed frame back
                    await websocket.send_text(json.dumps({
                        "type": "processed_frame",
                        "data": f"data:image/jpeg;base64,{encoded_img}",
                        "names": recognized_names
                    }))
                    
                except Exception as e:
                    logger.error(f"Error handling frame: {e}")
                    
            elif msg_type == "start_enroll":
                enroll_username = message.get("name", "").strip()
                if enroll_username:
                    enrollment_mode = True
                    enroll_img_count = 0
                    enroll_captured_faces = []
                    logger.info(f"Starting enrollment capture for: {enroll_username}")
                    await websocket.send_text(json.dumps({
                        "type": "enroll_status",
                        "status": "started",
                        "count": 0,
                        "message": f"Started enrollment for {enroll_username}. Please look at the camera."
                    }))
                else:
                    await websocket.send_text(json.dumps({
                        "type": "enroll_status",
                        "status": "error",
                        "count": 0,
                        "message": "Username cannot be empty."
                    }))
                    
            elif msg_type == "cancel_enroll":
                enrollment_mode = False
                enroll_username = ""
                enroll_captured_faces = []
                enroll_img_count = 0
                logger.info("Enrollment cancelled by client.")
                await websocket.send_text(json.dumps({
                    "type": "enroll_status",
                    "status": "cancelled",
                    "count": 0,
                    "message": "Enrollment cancelled."
                }))
                
            elif msg_type == "chat":
                query = message.get("data", "")
                voice_mode = message.get("voice_mode", "browser")
                
                result = process_nlp_query(query, api_key=GEMINI_API_KEY)
                
                # Speak backend-side if requested
                if voice_mode == "backend":
                    speak_local(result["response"])
                    
                await websocket.send_text(json.dumps({
                    "type": "chat_response",
                    "query": query,
                    "response": result["response"],
                    "is_command": result["is_command"]
                }))
                
    except WebSocketDisconnect:
        logger.info("WebSocket disconnected.")
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
    finally:
        active_connections.remove(websocket)

# Mount the static files of the frontend
# Since the dashboard uses index.html, we mount it at "/"
# Make sure frontend folder exists first
frontend_dir = Path(__file__).resolve().parent.parent / "frontend"
frontend_dir.mkdir(parents=True, exist_ok=True)

app.mount("/", StaticFiles(directory=str(frontend_dir), html=True), name="frontend")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend.app:app", host=HOST, port=PORT, reload=True)
