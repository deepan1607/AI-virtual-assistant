import re
import logging
import json
import urllib.request
import urllib.error
from backend.config import GEMINI_API_KEY
from backend.automation import (
    take_screenshot, lock_workstation, open_app, 
    open_website, google_search, youtube_search, 
    set_volume, get_system_telemetry
)

logger = logging.getLogger("assistant.nlp")

# Intent regex patterns for local commands
COMMANDS_INTENTS = [
    # Telemetry / Status
    (r"(system status|telemetry|cpu|ram|memory|usage|status)", "telemetry"),
    # Volume Control
    (r"volume up|turn up volume|increase volume", "volume_up"),
    (r"volume down|turn down volume|decrease volume", "volume_down"),
    (r"\bmute\b|\bunmute\b|toggle volume", "volume_mute"),
    # Screenshot
    (r"take (a )?screenshot|capture (the )?screen|screenshot", "screenshot"),
    # Lock screen
    (r"lock (my )?(pc|computer|system|workstation)", "lock"),
    # Open Apps
    (r"open notepad|notepad", "open_notepad"),
    (r"open calculator|open calc|calculator|calc", "open_calculator"),
    (r"open paint|paint|mspaint", "open_paint"),
    (r"open cmd|open command prompt|command prompt", "open_cmd"),
    (r"open explorer|file explorer|explorer", "open_explorer"),
    # YouTube / Google Search
    (r"search youtube for (.+)|youtube search (.+)|youtube (.+)", "youtube_search"),
    (r"search google for (.+)|google search (.+)|search for (.+)|google (.+)", "google_search"),
    # Open Websites
    (r"open (website )?([a-zA-Z0-9.-]+\.[a-zA-Z]{2,})", "open_website"),
]

def query_gemini_api(prompt: str, api_key: str) -> str:
    """Queries the Gemini API directly using urllib to avoid dependency issues."""
    if not api_key:
        return ""
        
    url = f"https://generativetoolkit.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={api_key}"
    
    headers = {"Content-Type": "application/json"}
    data = {
        "contents": [
            {
                "parts": [
                    {"text": prompt}
                ]
            }
        ]
    }
    
    try:
        req_data = json.dumps(data).encode("utf-8")
        req = urllib.request.Request(url, data=req_data, headers=headers, method="POST")
        
        with urllib.request.urlopen(req, timeout=10) as response:
            res_body = response.read().decode("utf-8")
            res_json = json.loads(res_body)
            # Extract text response from Gemini structure
            text = res_json['candidates'][0]['content']['parts'][0]['text']
            return text.strip()
    except urllib.error.HTTPError as e:
        logger.error(f"Gemini API HTTP Error: {e.code} - {e.read().decode('utf-8')}")
    except Exception as e:
        logger.error(f"Failed to query Gemini API: {e}")
        
    return ""

def process_nlp_query(query: str, api_key: str = None) -> dict:
    """
    Parses queries, executes matching commands, or falls back to Gemini API.
    Returns:
        dict: {
            "query": query,
            "response": response_text,
            "is_command": bool,
            "action": str or None,
            "data": dict or None
        }
    """
    clean_query = query.lower().strip()
    
    # Check for empty query
    if not clean_query:
        return {
            "query": query,
            "response": "I didn't catch that. Could you please repeat?",
            "is_command": False,
            "action": None,
            "data": None
        }
        
    # Check commands
    for pattern, action in COMMANDS_INTENTS:
        match = re.search(pattern, clean_query)
        if match:
            # We matched a command
            logger.info(f"Matched command intent: {action}")
            
            if action == "telemetry":
                tel = get_system_telemetry()
                resp = f"System telemetry gathered. CPU usage is at {tel['cpu']}%, memory usage is at {tel['memory']}%, and disk usage is at {tel['disk']}%."
                return {
                    "query": query,
                    "response": resp,
                    "is_command": True,
                    "action": "telemetry",
                    "data": tel
                }
                
            elif action == "volume_up":
                success = set_volume("up")
                resp = "Increasing volume." if success else "Failed to adjust volume."
                return {"query": query, "response": resp, "is_command": True, "action": "volume_up", "data": None}
                
            elif action == "volume_down":
                success = set_volume("down")
                resp = "Decreasing volume." if success else "Failed to adjust volume."
                return {"query": query, "response": resp, "is_command": True, "action": "volume_down", "data": None}
                
            elif action == "volume_mute":
                success = set_volume("mute")
                resp = "Toggling volume mute status." if success else "Failed to toggle volume mute."
                return {"query": query, "response": resp, "is_command": True, "action": "volume_mute", "data": None}
                
            elif action == "screenshot":
                filepath = take_screenshot()
                if filepath:
                    filename = os.path.basename(filepath)
                    resp = f"Screenshot captured successfully and saved as {filename}."
                    return {"query": query, "response": resp, "is_command": True, "action": "screenshot", "data": {"filepath": filepath}}
                else:
                    return {"query": query, "response": "Sorry, I was unable to capture a screenshot.", "is_command": True, "action": "screenshot", "data": None}
                    
            elif action == "lock":
                # Give a 2-second warning via response text before locking, though the lock command executes immediately
                lock_workstation()
                return {"query": query, "response": "Locking workstation now. Goodbye!", "is_command": True, "action": "lock", "data": None}
                
            elif action == "open_notepad":
                open_app("notepad")
                return {"query": query, "response": "Opening Notepad.", "is_command": True, "action": "open_app", "data": {"app": "notepad"}}
                
            elif action == "open_calculator":
                open_app("calculator")
                return {"query": query, "response": "Opening Calculator.", "is_command": True, "action": "open_app", "data": {"app": "calculator"}}
                
            elif action == "open_paint":
                open_app("paint")
                return {"query": query, "response": "Opening Paint.", "is_command": True, "action": "open_app", "data": {"app": "paint"}}
                
            elif action == "open_cmd":
                open_app("cmd")
                return {"query": query, "response": "Opening Command Prompt.", "is_command": True, "action": "open_app", "data": {"app": "cmd"}}
                
            elif action == "open_explorer":
                open_app("explorer")
                return {"query": query, "response": "Opening File Explorer.", "is_command": True, "action": "open_app", "data": {"app": "explorer"}}
                
            elif action == "youtube_search":
                search_query = match.group(1) or match.group(2) or match.group(3)
                youtube_search(search_query)
                return {"query": query, "response": f"Searching YouTube for '{search_query}'.", "is_command": True, "action": "youtube_search", "data": {"query": search_query}}
                
            elif action == "google_search":
                search_query = match.group(1) or match.group(2) or match.group(3) or match.group(4)
                google_search(search_query)
                return {"query": query, "response": f"Searching Google for '{search_query}'.", "is_command": True, "action": "google_search", "data": {"query": search_query}}
                
            elif action == "open_website":
                domain = match.group(2)
                open_website(domain)
                return {"query": query, "response": f"Opening website {domain}.", "is_command": True, "action": "open_website", "data": {"domain": domain}}

    # If it is not a command, try LLM or Offline Fallbacks
    current_key = api_key or GEMINI_API_KEY
    if current_key:
        llm_response = query_gemini_api(query, current_key)
        if llm_response:
            return {
                "query": query,
                "response": llm_response,
                "is_command": False,
                "action": None,
                "data": None
            }

    # Offline Fallback Responses
    fallback_map = {
        r"\b(hello|hi|hey|greetings)\b": "Hello! I am your AI Virtual Assistant. How can I help you today?",
        r"\b(who are you|what is your name|your name)\b": "I am your AI Virtual Assistant, powered by Python and OpenCV. I can manage your desktop, identify you via your webcam, and assist with automations.",
        r"\b(what can you do|features|capabilities|help)\b": "I can: \n1. Detect and recognize your face (try Face Enrollment!).\n2. Open system apps (Notepad, Calculator, CMD, Paint, Explorer).\n3. Change volume, take screenshots, and lock your screen.\n4. Search Google and YouTube or open any URL.\n5. Answer general questions (requires Gemini API Key in Settings).",
        r"\b(joke|tell me a joke)\b": "Why did the AI go to therapy? Because it had too many unresolved dependencies!",
        r"\b(weather)\b": "I don't have internet weather APIs configured right now, but you can say 'google weather' to check it in your browser!",
        r"\b(time|date|day)\b": f"The current system time is {datetime.datetime.now().strftime('%H:%M:%S')} and the date is {datetime.datetime.now().strftime('%B %d, %Y')}."
    }
    
    for pat, resp in fallback_map.items():
        if re.search(pat, clean_query):
            return {
                "query": query,
                "response": resp,
                "is_command": False,
                "action": None,
                "data": None
            }
            
    # Default fallback
    default_resp = "I can process commands like 'take screenshot', 'open notepad', 'volume up', 'search google for cookies', or answer general chats. (Note: Please add a Gemini API Key in the Settings to get smart LLM answers!)."
    return {
        "query": query,
        "response": default_resp,
        "is_command": False,
        "action": None,
        "data": None
    }

if __name__ == "__main__":
    import sys
    logging.basicConfig(level=logging.INFO)
    
    # Test command parsing
    test_queries = [
        "hello",
        "open notepad",
        "search youtube for python programming",
        "lock my computer",
        "take a screenshot",
        "tell me a joke",
        "what is the meaning of life?"
    ]
    
    print("Testing NLP Module Offline Responses:")
    for q in test_queries:
        res = process_nlp_query(q)
        print(f"Query: '{q}' -> Response: '{res['response']}' (Action: {res['action']})")
