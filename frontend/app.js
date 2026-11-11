/**
 * Real-Time Voice AI Agent Client
 * Manages Web Audio API capturing, low-latency playback buffer,
 * WebSocket streaming, animated sound orb canvas visualizer, and instant barge-in.
 */

// Application State
let ws = null;
let isConnected = false;
let isCallActive = false;
let audioContext = null;
let micStream = null;
let micNode = null;
let micAnalyser = null;
let speakerAnalyser = null;
let nextPlayTime = 0;
let activeAudioSources = [];
let animFrameId = null;

// DOM Elements
const connectionStatus = document.getElementById("connectionStatus");
const stateBadge = document.getElementById("stateBadge");
const toggleCallBtn = document.getElementById("toggleCallBtn");
const callBtnText = document.getElementById("callBtnText");
const interruptBtn = document.getElementById("interruptBtn");
const handsFreeToggle = document.getElementById("handsFreeToggle");
const pushToTalkBtn = document.getElementById("pushToTalkBtn");
const visualizerCanvas = document.getElementById("visualizerCanvas");
const orbGlow = document.getElementById("orbGlow");
const orbStateText = document.getElementById("orbStateText");
const messagesContainer = document.getElementById("messagesContainer");
const interimPreview = document.getElementById("interimPreview");
const interimText = document.getElementById("interimText");
const manualTextInput = document.getElementById("manualTextInput");
const sendTextBtn = document.getElementById("sendTextBtn");
const tabTranscript = document.getElementById("tabTranscript");
const tabAppointments = document.getElementById("tabAppointments");
const appointmentsContainer = document.getElementById("appointmentsContainer");
const aptsList = document.getElementById("aptsList");
const aptCount = document.getElementById("aptCount");
const emptyAptsNotice = document.getElementById("emptyAptsNotice");
const clearChatBtn = document.getElementById("clearChatBtn");

// Latency DOM
const metricTtfa = document.getElementById("metricTtfa");
const metricStt = document.getElementById("metricStt");
const metricLlm = document.getElementById("metricLlm");
const metricTts = document.getElementById("metricTts");
const budgetStatus = document.getElementById("budgetStatus");

// Canvas Context
const ctx = visualizerCanvas.getContext("2d");

// Initialize Canvas Visualizer
function initVisualizer() {
  const width = visualizerCanvas.width;
  const height = visualizerCanvas.height;
  const centerX = width / 2;
  const centerY = height / 2;
  let angle = 0;

  function render() {
    animFrameId = requestAnimationFrame(render);
    ctx.clearRect(0, 0, width, height);

    let micVol = 0;
    if (micAnalyser && isCallActive) {
      const data = new Uint8Array(micAnalyser.frequencyBinCount);
      micAnalyser.getByteFrequencyData(data);
      let sum = 0;
      for (let i = 0; i < data.length; i++) sum += data[i];
      micVol = sum / data.length / 255;
    }

    let spkVol = 0;
    if (speakerAnalyser) {
      const data = new Uint8Array(speakerAnalyser.frequencyBinCount);
      speakerAnalyser.getByteFrequencyData(data);
      let sum = 0;
      for (let i = 0; i < data.length; i++) sum += data[i];
      spkVol = sum / data.length / 255;
    }

    const activeVol = Math.max(micVol, spkVol);
    angle += 0.03 + (activeVol * 0.05);

    // Dynamic Orb Pulsing Rings
    const baseRadius = 75 + (activeVol * 45);
    const numPoints = 64;

    ctx.save();
    ctx.translate(centerX, centerY);

    // Outer glow ring
    ctx.beginPath();
    for (let i = 0; i <= numPoints; i++) {
      const theta = (i / numPoints) * Math.PI * 2;
      const wave = Math.sin(theta * 6 + angle) * (6 + activeVol * 20);
      const r = baseRadius + wave;
      const x = Math.cos(theta) * r;
      const y = Math.sin(theta) * r;
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
    ctx.closePath();

    if (spkVol > 0.05) {
      ctx.strokeStyle = "rgba(192, 132, 252, 0.85)"; // Assistant speaking purple
      ctx.shadowColor = "rgba(192, 132, 252, 0.9)";
      orbGlow.className = "orb-center-glow speaking";
    } else if (micVol > 0.05) {
      ctx.strokeStyle = "rgba(0, 242, 254, 0.85)"; // User speaking cyan
      ctx.shadowColor = "rgba(0, 242, 254, 0.9)";
      orbGlow.className = "orb-center-glow listening";
    } else {
      ctx.strokeStyle = "rgba(255, 255, 255, 0.2)";
      ctx.shadowColor = "transparent";
      orbGlow.className = "orb-center-glow";
    }

    ctx.lineWidth = 3;
    ctx.shadowBlur = 15;
    ctx.stroke();

    // Inner secondary particle ring
    ctx.beginPath();
    for (let i = 0; i <= numPoints; i++) {
      const theta = (i / numPoints) * Math.PI * 2;
      const wave = Math.cos(theta * 4 - angle * 1.5) * (4 + activeVol * 12);
      const r = (baseRadius * 0.72) + wave;
      const x = Math.cos(theta) * r;
      const y = Math.sin(theta) * r;
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
    ctx.closePath();
    ctx.lineWidth = 1.5;
    ctx.stroke();

    ctx.restore();
  }

  render();
}

// Connect to WebSocket
function connectWebSocket() {
  const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
  const wsUrl = `${protocol}//${window.location.host}/ws/audio`;

  ws = new WebSocket(wsUrl);
  ws.binaryType = "arraybuffer";

  ws.onopen = () => {
    isConnected = true;
    connectionStatus.textContent = "Connected";
    connectionStatus.className = "status-chip connected";
    console.log("WebSocket connected to voice server.");
  };

  ws.onclose = () => {
    isConnected = false;
    isCallActive = false;
    connectionStatus.textContent = "Disconnected";
    connectionStatus.className = "status-chip disconnected";
    updateCallButtonUI();
    stopAudioRecording();
  };

  ws.onerror = (err) => {
    console.error("WebSocket error:", err);
  };

  ws.onmessage = async (event) => {
    if (typeof event.data === "string") {
      // JSON control event
      const msg = JSON.parse(event.data);
      handleServerControlEvent(msg);
    } else if (event.data instanceof ArrayBuffer) {
      // Binary PCM audio from server TTS
      playIncomingAudioChunk(event.data);
    }
  };
}

// Handle Server JSON Events
function handleServerControlEvent(msg) {
  switch (msg.type) {
    case "ready":
      console.log("Session initialized:", msg.session_id);
      break;

    case "state_change":
      updateStateBadge(msg.state);
      break;

    case "transcript":
      handleTranscriptEvent(msg);
      break;

    case "interruption":
      handleBargeInInterruption(msg);
      break;

    case "latency_report":
      updateLatencyDashboard(msg.metrics);
      break;
  }
}

// State Badge Update
function updateStateBadge(state) {
  stateBadge.textContent = state;
  stateBadge.className = `status-chip state-${state.toLowerCase()}`;
  orbStateText.textContent = state === "IDLE" ? "Listening for speech..." : state;

  if (state === "SPEAKING") {
    orbGlow.className = "orb-center-glow speaking";
  } else if (state === "LISTENING") {
    orbGlow.className = "orb-center-glow listening";
  } else {
    orbGlow.className = "orb-center-glow";
  }
}

// Update Latency Dashboard
function updateLatencyDashboard(m) {
  if (!m) return;
  metricTtfa.textContent = `${m.ttfa_ms} ms`;
  metricStt.textContent = `${m.stt_latency_ms} ms`;
  metricLlm.textContent = `${m.llm_ttft_ms} ms`;
  metricTts.textContent = `${m.tts_ttfb_ms} ms`;

  if (m.ttfa_ms <= 800) {
    budgetStatus.textContent = "Ultra Fast (<800ms)";
    budgetStatus.className = "budget-badge-pill green";
  } else if (m.ttfa_ms <= 1200) {
    budgetStatus.textContent = "Acceptable (<1200ms)";
    budgetStatus.className = "budget-badge-pill yellow";
  } else {
    budgetStatus.textContent = "High Delay (>1200ms)";
    budgetStatus.className = "budget-badge-pill red";
  }
}

// Append or Update Transcript Bubbles
let currentAssistantBubble = null;

function handleTranscriptEvent(msg) {
  if (msg.role === "user") {
    if (!msg.is_final) {
      // Interim user speech preview
      interimPreview.classList.remove("hidden");
      interimText.textContent = msg.text;
    } else {
      interimPreview.classList.add("hidden");
      appendMessage("user", msg.text);
    }
  } else if (msg.role === "assistant") {
    appendMessage("assistant", msg.text);
    // Refresh appointments list if booking was confirmed
    if (msg.text.toLowerCase().includes("confirmed") || msg.text.toLowerCase().includes("booking id")) {
      loadAppointments();
    }
  }
}

function appendMessage(role, text) {
  const bubble = document.createElement("div");
  bubble.className = `message-bubble ${role}`;

  const sender = document.createElement("span");
  sender.className = "message-sender";
  sender.textContent = role === "user" ? "You (Caller)" : "Maya (Voice AI)";

  const body = document.createElement("div");
  body.textContent = text;

  bubble.appendChild(sender);
  bubble.appendChild(body);

  messagesContainer.appendChild(bubble);
  messagesContainer.scrollTop = messagesContainer.scrollHeight;
}

// Barge-in (Interruption) Playback Halt
function handleBargeInInterruption(msg) {
  console.log("⚡ Instant barge-in: stopping speaker playback immediately.");
  // Stop all currently playing audio source nodes
  activeAudioSources.forEach((src) => {
    try {
      src.stop();
      src.disconnect();
    } catch (e) {}
  });
  activeAudioSources = [];
  nextPlayTime = 0;
  orbGlow.className = "orb-center-glow listening";
  updateStateBadge("LISTENING");
}

// Audio Recording (Microphone -> PCM16 16kHz -> WebSocket)
async function startAudioRecording() {
  if (!audioContext) {
    audioContext = new (window.AudioContext || window.webkitAudioContext)({
      sampleRate: 16000,
    });
  }

  if (audioContext.state === "suspended") {
    await audioContext.resume();
  }

  micStream = await navigator.mediaDevices.getUserMedia({
    audio: {
      channelCount: 1,
      sampleRate: 16000,
      echoCancellation: true,
      noiseSuppression: true,
      autoGainControl: true,
    },
  });

  const source = audioContext.createMediaStreamSource(micStream);
  micAnalyser = audioContext.createAnalyser();
  micAnalyser.fftSize = 256;
  source.connect(micAnalyser);

  // ScriptProcessor for raw PCM chunk extraction (320 samples = 20ms at 16kHz)
  const bufferSize = 512;
  micNode = audioContext.createScriptProcessor(bufferSize, 1, 1);

  micNode.onaudioprocess = (e) => {
    if (!isCallActive || !ws || ws.readyState !== WebSocket.OPEN) return;

    const inputData = e.inputBuffer.getChannelData(0);
    // Convert float32 [-1, 1] to signed 16-bit PCM bytes
    const pcm16 = new Int16Array(inputData.length);
    for (let i = 0; i < inputData.length; i++) {
      const s = Math.max(-1, Math.min(1, inputData[i]));
      pcm16[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
    }
    ws.send(pcm16.buffer);
  };

  source.connect(micNode);
  micNode.connect(audioContext.destination);
}

function stopAudioRecording() {
  if (micStream) {
    micStream.getTracks().forEach((track) => track.stop());
    micStream = null;
  }
  if (micNode) {
    micNode.disconnect();
    micNode = null;
  }
}

// Audio Playback (Server PCM16 -> Speaker)
function playIncomingAudioChunk(arrayBuffer) {
  if (!audioContext) return;

  const int16 = new Int16Array(arrayBuffer);
  const float32 = new Float32Array(int16.length);
  for (let i = 0; i < int16.length; i++) {
    float32[i] = int16[i] / 32768.0;
  }

  const audioBuffer = audioContext.createBuffer(1, float32.length, 16000);
  audioBuffer.getChannelData(0).set(float32);

  const source = audioContext.createBufferSource();
  source.buffer = audioBuffer;

  if (!speakerAnalyser) {
    speakerAnalyser = audioContext.createAnalyser();
    speakerAnalyser.fftSize = 256;
  }

  source.connect(speakerAnalyser);
  speakerAnalyser.connect(audioContext.destination);

  const currentTime = audioContext.currentTime;
  const startTime = Math.max(currentTime, nextPlayTime);
  source.start(startTime);
  nextPlayTime = startTime + audioBuffer.duration;

  activeAudioSources.push(source);
  source.onended = () => {
    activeAudioSources = activeAudioSources.filter((s) => s !== source);
  };
}

// UI Call Controls
function updateCallButtonUI() {
  if (isCallActive) {
    toggleCallBtn.className = "primary-btn call-active";
    toggleCallBtn.innerHTML = '<span class="btn-icon">🛑</span><span>End Call</span>';
  } else {
    toggleCallBtn.className = "primary-btn call-start";
    toggleCallBtn.innerHTML = '<span class="btn-icon">📞</span><span>Start Voice Call</span>';
  }
}

toggleCallBtn.addEventListener("click", async () => {
  if (!isCallActive) {
    // Start Call
    if (!ws || ws.readyState !== WebSocket.OPEN) {
      connectWebSocket();
    }
    await startAudioRecording();
    isCallActive = true;
    updateCallButtonUI();
    updateStateBadge("LISTENING");
  } else {
    // End Call
    isCallActive = false;
    stopAudioRecording();
    updateCallButtonUI();
    updateStateBadge("IDLE");
  }
});

// Manual Barge-In Button
interruptBtn.addEventListener("click", () => {
  if (ws && ws.readyState === WebSocket.OPEN) {
    ws.send(JSON.stringify({ type: "interrupt" }));
    handleBargeInInterruption();
  }
});

// Push-to-Talk Toggle
handsFreeToggle.addEventListener("change", (e) => {
  if (e.target.checked) {
    pushToTalkBtn.classList.add("hidden");
  } else {
    pushToTalkBtn.classList.remove("hidden");
  }
});

// Send Manual Text Message
function sendTextMessage() {
  const text = manualTextInput.value.trim();
  if (text && ws && ws.readyState === WebSocket.OPEN) {
    appendMessage("user", text);
    ws.send(JSON.stringify({ type: "user_text", text: text }));
    manualTextInput.value = "";
    updateStateBadge("THINKING");
  }
}

sendTextBtn.addEventListener("click", sendTextMessage);
manualTextInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter") sendTextMessage();
});

// Quick Scenarios Pills
document.querySelectorAll(".pill").forEach((btn) => {
  btn.addEventListener("click", () => {
    const prompt = btn.dataset.prompt;
    manualTextInput.value = prompt;
    sendTextMessage();
  });
});

// Tabs: Transcript vs Appointments
tabTranscript.addEventListener("click", () => {
  tabTranscript.classList.add("active");
  tabAppointments.classList.remove("active");
  messagesContainer.classList.remove("hidden");
  appointmentsContainer.classList.add("hidden");
});

tabAppointments.addEventListener("click", () => {
  tabAppointments.classList.add("active");
  tabTranscript.classList.remove("active");
  messagesContainer.classList.add("hidden");
  appointmentsContainer.classList.remove("hidden");
  loadAppointments();
});

async function loadAppointments() {
  try {
    const res = await fetch("/api/appointments");
    const data = await res.json();
    const apts = data.appointments || [];
    aptCount.textContent = apts.length;

    if (apts.length === 0) {
      emptyAptsNotice.classList.remove("hidden");
      aptsList.innerHTML = "";
    } else {
      emptyAptsNotice.classList.add("hidden");
      aptsList.innerHTML = apts
        .map(
          (apt) => `
        <div class="apt-card">
          <div>
            <div class="apt-name">${apt.patient_name} (${apt.id})</div>
            <div class="apt-details">${apt.doctor} • ${apt.date} at ${apt.time_slot} • ${apt.service}</div>
          </div>
          <span class="apt-badge">${apt.status.toUpperCase()}</span>
        </div>
      `
        )
        .join("");
    }
  } catch (err) {
    console.error("Failed to load appointments:", err);
  }
}

// Clear chat
clearChatBtn.addEventListener("click", () => {
  messagesContainer.innerHTML = "";
});

// Auto-connect on load
window.addEventListener("load", () => {
  initVisualizer();
  connectWebSocket();
  loadAppointments();
});
