// --- CONFIG & STATE ---
let ws;
let wsUrl = `ws://${window.location.host}/ws`;
if (window.location.protocol === 'https:') {
    wsUrl = `wss://${window.location.host}/ws`;
}

let stream = null;
let captureInterval = null;
const FPS = 15; // Webcam stream FPS

// UI Elements
const webcamVideo = document.getElementById('webcamVideo');
const cameraCanvas = document.getElementById('cameraCanvas');
const ctx = cameraCanvas.getContext('2d');
const activeUserTag = document.getElementById('activeUserTag');
const connectionStatus = document.getElementById('connectionStatus');
const connectionLabel = connectionStatus.querySelector('.status-label');

const chatMessages = document.getElementById('chatMessages');
const chatInput = document.getElementById('chatInput');
const chatSendBtn = document.getElementById('chatSendBtn');
const voiceListenBtn = document.getElementById('voiceListenBtn');
const voiceModeSelect = document.getElementById('voiceModeSelect');
const visualWaveform = document.getElementById('visualWaveform');

const enrollNameInput = document.getElementById('enrollNameInput');
const enrollBtn = document.getElementById('enrollBtn');
const cancelEnrollBtn = document.getElementById('cancelEnrollBtn');
const enrollmentOverlay = document.getElementById('enrollmentOverlay');
const enrollProgressText = enrollmentOverlay.querySelector('.enroll-progress-text');

const openSettingsBtn = document.getElementById('openSettingsBtn');
const closeSettingsBtn = document.getElementById('closeSettingsBtn');
const settingsModal = document.getElementById('settingsModal');
const apiKeyInput = document.getElementById('apiKeyInput');
const toggleApiKeyVisibility = document.getElementById('toggleApiKeyVisibility');
const saveSettingsBtn = document.getElementById('saveSettingsBtn');
const enrolledUsersList = document.getElementById('enrolledUsersList');

const cpuProgress = document.getElementById('cpuProgress');
const ramProgress = document.getElementById('ramProgress');
const cpuVal = document.getElementById('cpuVal');
const ramVal = document.getElementById('ramVal');
const telemetryUser = document.getElementById('telemetryUser');
const telemetryDisk = document.getElementById('telemetryDisk');

// Speech API Support Check
const BrowserSpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
let browserRecognizer = null;

if (BrowserSpeechRecognition) {
    browserRecognizer = new BrowserSpeechRecognition();
    browserRecognizer.continuous = false;
    browserRecognizer.interimResults = false;
    browserRecognizer.lang = 'en-US';
} else {
    console.warn("Browser Speech Recognition not supported in this browser.");
}

// --- INIT APP ---
document.addEventListener('DOMContentLoaded', () => {
    initWebSocket();
    startWebcam();
    setupEventListeners();
    fetchConfig();
    
    // Set circle circumferences
    const radius = 32;
    const circumference = 2 * Math.PI * radius; // ~201.06
    cpuProgress.style.strokeDasharray = `${circumference} ${circumference}`;
    ramProgress.style.strokeDasharray = `${circumference} ${circumference}`;
    cpuProgress.style.strokeDashoffset = circumference;
    ramProgress.style.strokeDashoffset = circumference;
});

// --- WEBCAM MANAGEMENT ---
async function startWebcam() {
    try {
        stream = await navigator.mediaDevices.getUserMedia({
            video: { width: 640, height: 480, frameRate: FPS }
        });
        webcamVideo.srcObject = stream;
        
        webcamVideo.onloadedmetadata = () => {
            cameraCanvas.width = webcamVideo.videoWidth;
            cameraCanvas.height = webcamVideo.videoHeight;
            startFrameStreaming();
        };
    } catch (err) {
        console.error("Error accessing webcam: ", err);
        // Draw placeholder image on canvas
        ctx.fillStyle = '#0a0915';
        ctx.fillRect(0, 0, cameraCanvas.width || 640, cameraCanvas.height || 480);
        ctx.font = '16px Outfit';
        ctx.fillStyle = '#ff007f';
        ctx.textAlign = 'center';
        ctx.fillText('Webcam Unavailable', (cameraCanvas.width || 640) / 2, (cameraCanvas.height || 480) / 2);
    }
}

function startFrameStreaming() {
    if (captureInterval) clearInterval(captureInterval);
    
    const tempCanvas = document.createElement('canvas');
    tempCanvas.width = 320; // Send lower res frame for performance
    tempCanvas.height = 240;
    const tempCtx = tempCanvas.getContext('2d');
    
    captureInterval = setInterval(() => {
        if (ws && ws.readyState === WebSocket.OPEN && webcamVideo.readyState === webcamVideo.HAVE_ENOUGH_DATA) {
            tempCtx.drawImage(webcamVideo, 0, 0, tempCanvas.width, tempCanvas.height);
            const base64Frame = tempCanvas.toDataURL('image/jpeg', 0.6);
            
            ws.send(JSON.stringify({
                type: 'frame',
                data: base64Frame
            }));
        }
    }, 1000 / FPS);
}

// --- WEBSOCKET COMMUNICATION ---
function initWebSocket() {
    ws = new WebSocket(wsUrl);
    
    ws.onopen = () => {
        connectionStatus.className = 'status-indicator connected';
        connectionLabel.textContent = 'Connected';
        console.log("WebSocket connected.");
    };
    
    ws.onclose = () => {
        connectionStatus.className = 'status-indicator disconnected';
        connectionLabel.textContent = 'Offline';
        console.log("WebSocket disconnected. Retrying in 3 seconds...");
        setTimeout(initWebSocket, 3000);
    };
    
    ws.onerror = (err) => {
        console.error("WebSocket error: ", err);
    };
    
    ws.onmessage = (event) => {
        const message = JSON.parse(event.data);
        const msgType = message.type;
        
        switch (msgType) {
            case 'processed_frame':
                renderProcessedFrame(message.data, message.names);
                break;
                
            case 'enroll_status':
                handleEnrollStatus(message);
                break;
                
            case 'chat_response':
                handleChatResponse(message);
                break;
                
            case 'greeting':
                handleGreeting(message);
                break;
                
            case 'telemetry':
                updateTelemetryUI(message.data);
                break;
                
            default:
                break;
        }
    };
}

function renderProcessedFrame(base64Img, names) {
    const img = new Image();
    img.src = base64Img;
    img.onload = () => {
        ctx.drawImage(img, 0, 0, cameraCanvas.width, cameraCanvas.height);
    };
    
    // Update badge status
    if (names && names.length > 0) {
        activeUserTag.textContent = names.join(', ');
        activeUserTag.className = 'badge'; // Default styling
    } else {
        activeUserTag.textContent = 'Detecting...';
    }
}

// --- TELEMETRY PROGRESS MATH ---
function updateTelemetryUI(data) {
    const radius = 32;
    const circumference = 2 * Math.PI * radius;
    
    // CPU
    const cpu = data.cpu;
    const cpuOffset = circumference - (cpu / 100) * circumference;
    cpuProgress.style.strokeDashoffset = cpuOffset;
    cpuVal.textContent = `${cpu}%`;
    
    // RAM
    const ram = data.memory;
    const ramOffset = circumference - (ram / 100) * circumference;
    ramProgress.style.strokeDashoffset = ramOffset;
    ramVal.textContent = `${ram}%`;
    
    // Disk & Active User
    telemetryDisk.textContent = `${data.disk}%`;
    telemetryUser.textContent = data.latest_recognized_user;
}

// --- CHAT INTERACTION ---
function addMessage(text, sender) {
    const messageDiv = document.createElement('div');
    messageDiv.className = `message ${sender}-message`;
    
    const messageContent = document.createElement('div');
    messageContent.className = 'message-content';
    messageContent.innerText = text;
    
    messageDiv.appendChild(messageContent);
    chatMessages.appendChild(messageDiv);
    
    // Scroll to bottom
    chatMessages.scrollTop = chatMessages.scrollHeight;
}

function handleChatResponse(data) {
    addMessage(data.response, 'assistant');
    
    // Handle waveform state if assistant is speaking
    const voiceMode = voiceModeSelect.value;
    
    if (voiceMode === 'browser') {
        speakBrowser(data.response);
    } else if (voiceMode === 'backend') {
        // Backend takes care of speaking locally. 
        // Animate visualizer briefly to mock speaking
        animateWaveform('speaking', 3000);
    }
}

function sendChatMessage(text) {
    if (!text.trim()) return;
    
    addMessage(text, 'user');
    
    const voiceMode = voiceModeSelect.value;
    
    // Send via WebSocket if open
    if (ws && ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify({
            type: 'chat',
            data: text,
            voice_mode: voiceMode
        }));
    } else {
        // Fallback HTTP POST
        fetch('/api/chat', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ query: text, voice_mode: voiceMode })
        })
        .then(res => res.json())
        .then(data => {
            handleChatResponse(data);
        })
        .catch(err => {
            console.error("HTTP chat fail: ", err);
            addMessage("Unable to reach backend. Check connection.", "system");
        });
    }
}

// --- VOICE RECOGNITION (STT) & SPEECH (TTS) ---
function startListening() {
    const voiceMode = voiceModeSelect.value;
    
    // Check if voice mode is set to silent or browser support missing
    if (voiceMode === 'silent') {
        addMessage("Speech input disabled in silent mode.", "system");
        return;
    }
    
    // Browser voice mode uses Web Speech API
    if (voiceMode === 'browser') {
        if (!browserRecognizer) {
            addMessage("Browser voice recognition is not supported in this browser.", "system");
            return;
        }
        
        voiceListenBtn.classList.add('active');
        visualWaveform.className = 'waveform-container listening';
        
        browserRecognizer.start();
        
        browserRecognizer.onresult = (event) => {
            const transcript = event.results[0][0].transcript;
            chatInput.value = transcript;
            sendChatMessage(transcript);
            chatInput.value = '';
        };
        
        browserRecognizer.onerror = (err) => {
            console.error("Recognition error: ", err);
            stopListeningState();
        };
        
        browserRecognizer.onend = () => {
            stopListeningState();
        };
    } else {
        // Host Voice Mode triggers SpeechRecognition on Python side
        // Send command text or trigger listening endpoint
        // Let's call the Python voice listener through a command
        addMessage("Listening on host system...", "system");
        voiceListenBtn.classList.add('active');
        visualWaveform.className = 'waveform-container listening';
        
        // Wait 3 seconds then stop UI listening state
        setTimeout(stopListeningState, 5000);
        
        // We will send a special keyword "listen voice" to trigger the host mic
        if (ws && ws.readyState === WebSocket.OPEN) {
            ws.send(JSON.stringify({
                type: 'chat',
                data: 'listen voice',
                voice_mode: 'backend'
            }));
        }
    }
}

function stopListeningState() {
    voiceListenBtn.classList.remove('active');
    visualWaveform.className = 'waveform-container';
}

function speakBrowser(text) {
    if (!window.speechSynthesis) return;
    
    // Cancel ongoing speak
    window.speechSynthesis.cancel();
    
    const utterance = new SpeechSynthesisUtterance(text);
    
    // Set female voice if available
    const voices = window.speechSynthesis.getVoices();
    const femaleVoice = voices.find(v => v.name.toLowerCase().includes('google us english') || v.name.toLowerCase().includes('zira') || v.name.toLowerCase().includes('female'));
    if (femaleVoice) {
        utterance.voice = femaleVoice;
    }
    
    utterance.onstart = () => {
        visualWaveform.className = 'waveform-container speaking';
    };
    
    utterance.onend = () => {
        visualWaveform.className = 'waveform-container';
    };
    
    window.speechSynthesis.speak(utterance);
}

function animateWaveform(mode, duration) {
    visualWaveform.className = `waveform-container ${mode}`;
    setTimeout(() => {
        visualWaveform.className = 'waveform-container';
    }, duration);
}

function handleGreeting(data) {
    // Show a small greeting system message
    addMessage(data.message, 'system');
    
    const voiceMode = voiceModeSelect.value;
    if (voiceMode === 'browser') {
        speakBrowser(data.message);
    }
}

// --- FACE ENROLLMENT ---
function handleEnrollStatus(data) {
    switch (data.status) {
        case 'started':
            enrollmentOverlay.classList.remove('hidden');
            enrollProgressText.textContent = "Look at camera...";
            enrollBtn.classList.add('hidden');
            cancelEnrollBtn.classList.remove('hidden');
            break;
            
        case 'capturing':
            enrollProgressText.textContent = `Capturing: ${data.count}/20`;
            break;
            
        case 'training':
            enrollProgressText.textContent = "Saving & Training model...";
            break;
            
        case 'success':
            addMessage(data.message, 'system');
            closeEnrollmentOverlay();
            fetchConfig(); // Reload enrolled users list
            break;
            
        case 'cancelled':
        case 'error':
            addMessage(data.message, 'system');
            closeEnrollmentOverlay();
            break;
    }
}

function closeEnrollmentOverlay() {
    enrollmentOverlay.classList.add('hidden');
    enrollBtn.classList.remove('hidden');
    cancelEnrollBtn.classList.add('hidden');
    enrollNameInput.value = '';
}

// --- CONFIG & SETTINGS ---
function fetchConfig() {
    fetch('/api/config')
        .then(res => res.json())
        .then(data => {
            apiKeyInput.value = data.gemini_api_key;
            
            // Populate enrolled users list
            enrolledUsersList.innerHTML = '';
            if (data.enrolled_users && data.enrolled_users.length > 0) {
                data.enrolled_users.forEach(user => {
                    const li = document.createElement('li');
                    li.innerHTML = `<span><i class="fa-solid fa-user"></i> ${user}</span> <span class="badge">Active</span>`;
                    enrolledUsersList.appendChild(li);
                });
            } else {
                enrolledUsersList.innerHTML = '<li>No faces enrolled yet.</li>';
            }
        })
        .catch(err => console.error("Error fetching config: ", err));
}

function saveSettings() {
    const key = apiKeyInput.value.strip ? apiKeyInput.value.strip() : apiKeyInput.value;
    
    fetch('/api/config', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ gemini_api_key: key })
    })
    .then(res => res.json())
    .then(data => {
        if (data.status === 'success') {
            addMessage("API key saved successfully.", "system");
            settingsModal.classList.add('hidden');
            fetchConfig();
        }
    })
    .catch(err => console.error("Error saving settings: ", err));
}

// --- EVENT LISTENERS ---
function setupEventListeners() {
    // Chat Send
    chatSendBtn.addEventListener('click', () => {
        sendChatMessage(chatInput.value);
        chatInput.value = '';
    });
    
    chatInput.addEventListener('keypress', (e) => {
        if (e.key === 'Enter') {
            sendChatMessage(chatInput.value);
            chatInput.value = '';
        }
    });
    
    // Voice Listen Button
    voiceListenBtn.addEventListener('click', () => {
        if (voiceListenBtn.classList.contains('active')) {
            if (browserRecognizer) browserRecognizer.stop();
            stopListeningState();
        } else {
            startListening();
        }
    });
    
    // Face Enrollment
    enrollBtn.addEventListener('click', () => {
        const name = enrollNameInput.value.trim();
        if (!name) {
            addMessage("Please enter a name before enrolling.", "system");
            return;
        }
        
        if (ws && ws.readyState === WebSocket.OPEN) {
            ws.send(JSON.stringify({
                type: 'start_enroll',
                name: name
            }));
        }
    });
    
    cancelEnrollBtn.addEventListener('click', () => {
        if (ws && ws.readyState === WebSocket.OPEN) {
            ws.send(JSON.stringify({
                type: 'cancel_enroll'
            }));
        }
    });
    
    // Modal controls
    openSettingsBtn.addEventListener('click', () => {
        fetchConfig();
        settingsModal.classList.remove('hidden');
    });
    
    closeSettingsBtn.addEventListener('click', () => {
        settingsModal.classList.add('hidden');
    });
    
    toggleApiKeyVisibility.addEventListener('click', () => {
        const type = apiKeyInput.getAttribute('type') === 'password' ? 'text' : 'password';
        apiKeyInput.setAttribute('type', type);
        const icon = toggleApiKeyVisibility.querySelector('i');
        icon.className = type === 'password' ? 'fa-solid fa-eye' : 'fa-solid fa-eye-slash';
    });
    
    saveSettingsBtn.addEventListener('click', saveSettings);
    
    // Grid automations cards click handlers
    document.querySelectorAll('.action-card').forEach(card => {
        card.addEventListener('click', () => {
            const command = card.getAttribute('data-cmd');
            sendChatMessage(command);
        });
    });
    
    // Web Speech API Voice synthesis voices list load (async)
    if (window.speechSynthesis) {
        window.speechSynthesis.onvoiceschanged = () => {
            // Pre-fetch voices
            window.speechSynthesis.getVoices();
        };
    }
}
