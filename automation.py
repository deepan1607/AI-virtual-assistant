import os
import subprocess
import webbrowser
import logging
import time
import datetime
from pathlib import Path
from backend.config import SCREENSHOTS_DIR

logger = logging.getLogger("assistant.automation")

# Optional imports that might be missing if dependencies are still installing
pyautogui = None
psutil = None

try:
    import pyautogui
except ImportError:
    logger.warning("pyautogui not yet installed. Screenshot and Volume automations will run in fallback mode.")

try:
    import psutil
except ImportError:
    logger.warning("psutil not yet installed. Telemetry will return mock data.")

def take_screenshot() -> str:
    """Takes a screenshot, saves it to screenshots directory, and returns the path."""
    if not pyautogui:
        logger.error("PyAutoGUI not available. Cannot take screenshot.")
        return ""
        
    try:
        timestamp = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        filename = f"screenshot_{timestamp}.png"
        filepath = SCREENSHOTS_DIR / filename
        
        # Take and save screenshot
        screenshot = pyautogui.screenshot()
        screenshot.save(str(filepath))
        logger.info(f"Screenshot saved to {filepath}")
        return str(filepath)
    except Exception as e:
        logger.error(f"Failed to take screenshot: {e}")
        return ""

def lock_workstation() -> bool:
    """Locks the Windows workstation using rundll32."""
    try:
        logger.info("Locking workstation...")
        subprocess.run("rundll32.exe user32.dll,LockWorkStation", shell=True)
        return True
    except Exception as e:
        logger.error(f"Failed to lock workstation: {e}")
        return False

def open_app(app_name: str) -> bool:
    """Opens a system application by name."""
    app_map = {
        "notepad": "notepad.exe",
        "calculator": "calc.exe",
        "calc": "calc.exe",
        "cmd": "cmd.exe",
        "command prompt": "cmd.exe",
        "paint": "mspaint.exe",
        "explorer": "explorer.exe",
    }
    
    clean_name = app_name.lower().strip()
    exec_name = app_map.get(clean_name)
    
    if not exec_name:
        # Fallback to direct subprocess invocation for other names
        # Check if it ends with .exe or just try executing it
        exec_name = clean_name if clean_name.endswith(".exe") else f"{clean_name}.exe"
        
    try:
        logger.info(f"Opening application: {exec_name}")
        subprocess.Popen(exec_name, start_new_session=True)
        return True
    except Exception as e:
        logger.error(f"Failed to open application {exec_name}: {e}")
        # Let's try starting it via explorer
        try:
            subprocess.Popen(f"start {exec_name}", shell=True)
            return True
        except Exception:
            return False

def open_website(url: str) -> bool:
    """Opens a website in the default browser."""
    try:
        if not url.startswith("http://") and not url.startswith("https://"):
            url = "https://" + url
        logger.info(f"Opening website: {url}")
        webbrowser.open_new_tab(url)
        return True
    except Exception as e:
        logger.error(f"Failed to open website {url}: {e}")
        return False

def google_search(query: str) -> bool:
    """Performs a Google search in the browser."""
    formatted_query = query.replace(" ", "+")
    url = f"https://www.google.com/search?q={formatted_query}"
    return open_website(url)

def youtube_search(query: str) -> bool:
    """Performs a YouTube search in the browser."""
    formatted_query = query.replace(" ", "+")
    url = f"https://www.youtube.com/results?search_query={formatted_query}"
    return open_website(url)

def set_volume(action: str) -> bool:
    """Simulates volume key presses using pyautogui."""
    if not pyautogui:
        logger.error("PyAutoGUI not available. Cannot change volume.")
        return False
        
    try:
        action = action.lower().strip()
        if "up" in action:
            logger.info("Volume Up")
            for _ in range(5):
                pyautogui.press("volumeup")
        elif "down" in action:
            logger.info("Volume Down")
            for _ in range(5):
                pyautogui.press("volumedown")
        elif "mute" in action or "unmute" in action:
            logger.info("Volume Mute Toggle")
            pyautogui.press("volumemute")
        return True
    except Exception as e:
        logger.error(f"Failed to set volume: {e}")
        return False

def get_system_telemetry() -> dict:
    """Retrieves current CPU, memory, and system metrics."""
    global psutil
    
    # Reload psutil if it was installed after import
    if psutil is None:
        try:
            import psutil
        except ImportError:
            pass
            
    if psutil:
        try:
            cpu = psutil.cpu_percent(interval=None)
            memory = psutil.virtual_memory().percent
            
            disk = psutil.disk_usage('/').percent
            
            battery = None
            if hasattr(psutil, "sensors_battery"):
                bat = psutil.sensors_battery()
                if bat:
                    battery = {
                        "percent": bat.percent,
                        "power_plugged": bat.power_plugged
                    }
                    
            # Get top 3 CPU consuming processes
            procs = []
            for proc in psutil.process_iter(['pid', 'name', 'cpu_percent']):
                try:
                    # Ignore processes with 0 cpu
                    if proc.info['cpu_percent'] and proc.info['cpu_percent'] > 0:
                        procs.append(proc.info)
                except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                    pass
            # Sort and get top 3
            procs = sorted(procs, key=lambda x: x['cpu_percent'], reverse=True)[:3]
            
            return {
                "cpu": cpu,
                "memory": memory,
                "disk": disk,
                "battery": battery,
                "top_processes": procs,
                "timestamp": time.time()
            }
        except Exception as e:
            logger.error(f"Error gathering telemetry: {e}")
            
    # Mock telemetry fallback
    import random
    return {
        "cpu": round(random.uniform(5.0, 25.0), 1),
        "memory": round(random.uniform(40.0, 60.0), 1),
        "disk": 52.4,
        "battery": {"percent": 88, "power_plugged": True},
        "top_processes": [{"pid": 1024, "name": "python.exe", "cpu_percent": 4.2}],
        "timestamp": time.time()
    }

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print("Testing system telemetry...")
    print(get_system_telemetry())
    
    print("Testing application launcher...")
    open_app("notepad")
    time.sleep(2)
    
    print("Testing screenshot...")
    path = take_screenshot()
    print(f"Screenshot taken: {path}")
