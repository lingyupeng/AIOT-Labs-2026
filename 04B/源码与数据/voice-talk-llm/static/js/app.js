const $ = (id) => document.getElementById(id);
const socket = io({ transports: ["websocket"] });
const messages = $("messages");
const input = $("message");
const record = $("record");
const historyKey = "voice-talk-history";
const roleSelect = $("persona");
const emotionSelect = $("emotion");
const roles = JSON.parse($("persona-config").textContent);
const defaultRole = roleSelect.value;
const panels = new Map();
let persona = defaultRole;
let history = loadHistory();
let ready = false;
let busy = false;
let recorder = null;
let starting = false;
let activeReply = null;
let started = 0;

function loadHistory() {
  try {
    const stored = JSON.parse(localStorage.getItem(historyKey) || "{}");
    return Array.isArray(stored) ? {[defaultRole]: stored} : stored || {};
  } catch {
    return {};
  }
}

function addMessage(role, text, speech = null, save = true) {
  const item = document.createElement("article");
  item.className = "message " + role;
  const author = document.createElement("strong");
  author.textContent = role === "user" ? "你" : roles[persona].name;
  if (speech) author.textContent += " · " + speech.label;
  const content = document.createElement("p");
  content.textContent = text;
  item.append(author, content);
  messages.append(item);
  messages.scrollTop = messages.scrollHeight;
  if (save) {
    history[persona] = [...(history[persona] || []), {role, text, speech}].slice(-30);
    localStorage.setItem(historyKey, JSON.stringify(history));
  }
  return item;
}

function showPersona() {
  const role = roles[persona];
  document.documentElement.style.setProperty("--persona", role.theme);
  $("conversation-title").textContent = "与" + role.name + "对话";
  $("rate").value = role.rate;
  $("rate-label").value = role.rate;
  const panel = panels.get(persona);
  messages.replaceChildren(...(panel || []));
  if (!panel) {
    (history[persona] || []).forEach(({role, text, speech}) => addMessage(role, text, speech, false));
  }
  messages.scrollTop = messages.scrollHeight;
}

function status(text, error = false) {
  $("feedback").textContent = text;
  $("feedback").classList.toggle("error", error);
}

function controls() {
  const recording = recorder?.state === "recording";
  record.disabled = !recording && (!ready || busy || starting);
  record.textContent = recording ? "结束录音" : "录音";
  record.setAttribute("aria-pressed", String(recording));
  $("send").disabled = !ready || busy || recording || starting;
  $("reset").disabled = !socket.connected || busy || recording || starting;
  roleSelect.disabled = busy || recording || starting;
  emotionSelect.disabled = busy || recording || starting;
  $("preview").disabled = !socket.connected || busy || recording || starting;
}

async function updateHealth() {
  let state = null;
  try {
    const result = await fetch("/health", {cache: "no-store"});
    if (result.ok) state = await result.json();
  } catch {
    // The connection indicator also covers a stopped Flask server.
  }
  ready = socket.connected && Boolean(state?.model_ready);
  $("connection").dataset.ready = String(ready);
  $("connection").textContent = ready ? "模型已连接" : socket.connected ? "模型未连接" : "连接断开";
  controls();
}

function begin(event, content, start = performance.now()) {
  busy = true;
  started = start;
  activeReply = null;
  document.querySelectorAll("audio").forEach((audio) => audio.pause());
  controls();
  socket.emit(event, {
    ...content, role: persona, emotion: emotionSelect.value, rate: Number($("rate").value),
  });
}

function audioElement(data) {
  const audio = document.createElement("audio");
  audio.controls = true;
  audio.src = `data:${data.mime};base64,${data.audio}`;
  audio.volume = Number($("volume").value) / 100;
  return audio;
}

function attachAudio(data) {
  if (!activeReply) return;
  const recordedAt = started;
  const audio = audioElement(data);
  audio.timings = data.timings;
  audio.addEventListener("playing", () => {
    audio.timings.browser_total = Math.round(performance.now() - recordedAt);
    audio.dataset.metrics = JSON.stringify(audio.timings);
    status(`语音已播放 · ${audio.timings.browser_total} ms`);
  }, {once: true});
  activeReply.append(audio);
  messages.scrollTop = messages.scrollHeight;
  if ($("autoplay").checked) {
    audio.play().catch(() => status("浏览器拦截了自动播放，请点击播放。"));
  } else {
    status("语音已就绪，点击播放。");
  }
}

showPersona();
socket.on("connect", updateHealth);
socket.on("disconnect", () => {
  ready = false;
  busy = false;
  status("连接断开，等待重新连接。", true);
  updateHealth();
});
socket.on("speech_recognition", ({text}) => {
  addMessage("user", text);
  status("识别完成，模型正在生成回复…");
});
socket.on("llm_response", ({text, speech}) => {
  activeReply = addMessage("assistant", text, speech);
  status("正在合成语音…");
});
socket.on("preview_audio", (data) => {
  busy = false;
  controls();
  const audio = audioElement(data);
  const {role, label, rate, pitch} = data.speech;
  const detail = document.createElement("span");
  detail.textContent = `${roles[role].name} · ${label} · ${rate} 语速 · ${pitch > 0 ? "+" : ""}${pitch} 半音`;
  $("preview-result").replaceChildren(detail, audio);
  status("");
  audio.play().catch(() => status("试听已就绪，点击播放。"));
});
socket.on("tts_audio", (data) => {
  busy = false;
  controls();
  attachAudio(data);
});
socket.on("process_error", ({message}) => {
  busy = false;
  controls();
  status(message, true);
});
setInterval(updateHealth, 2500);

$("compose").addEventListener("submit", (event) => {
  event.preventDefault();
  const text = input.value.trim();
  if (!text || !ready || busy || recorder?.state === "recording" || starting) return;
  addMessage("user", text);
  input.value = "";
  status("模型正在生成回复…");
  begin("text_message", {text});
});
$("reset").addEventListener("click", () => {
  busy = true;
  controls();
  socket.emit("reset_conversation", {role: persona}, () => {
    delete history[persona];
    panels.delete(persona);
    localStorage.setItem(historyKey, JSON.stringify(history));
    messages.replaceChildren();
    busy = false;
    controls();
    status("");
  });
});
roleSelect.addEventListener("change", () => {
  document.querySelectorAll("audio").forEach((audio) => audio.pause());
  panels.set(persona, Array.from(messages.children));
  persona = roleSelect.value;
  $("preview-result").replaceChildren();
  showPersona();
  status("");
});
$("preview").addEventListener("click", () => {
  status("正在生成试听…");
  begin("preview_voice", {});
});
$("rate").addEventListener("input", (event) => $("rate-label").value = event.target.value);
$("volume").addEventListener("input", (event) => {
  $("volume-label").value = event.target.value + "%";
  document.querySelectorAll("audio").forEach((audio) => audio.volume = event.target.value / 100);
});

record.addEventListener("click", async () => {
  if (recorder?.state === "recording") {
    recorder.stop();
    return;
  }
  if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
    status("浏览器不支持录音，可以继续输入文字。", true);
    return;
  }
  starting = true;
  controls();
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({audio: true});
    const current = new MediaRecorder(stream);
    recorder = current;
    const parts = [];
    current.ondataavailable = ({data}) => parts.push(data);
    current.onstop = () => {
      const stopped = performance.now();
      clearTimeout(limit);
      stream.getTracks().forEach((track) => track.stop());
      recorder = null;
      if (!ready) {
        controls();
        status("连接已断开，请重新录制。", true);
        return;
      }
      busy = true;
      controls();
      status("正在识别录音…");
      const reader = new FileReader();
      reader.onload = () => begin("voice_message", {audio: reader.result.split(",")[1]}, stopped);
      reader.onerror = () => {
        busy = false;
        controls();
        status("读取录音失败，请重新录制。", true);
      };
      reader.readAsDataURL(new Blob(parts, {type: current.mimeType}));
    };
    current.start();
    const limit = setTimeout(() => {
      if (current.state === "recording") current.stop();
    }, 30000);
    status("正在录音，再点一次结束。");
  } catch (error) {
    stream?.getTracks().forEach((track) => track.stop());
    recorder = null;
    status(error.name === "NotAllowedError" ? "麦克风权限被拒绝，可以继续输入文字。" : "无法启动录音，可以继续输入文字。", true);
  } finally {
    starting = false;
    controls();
  }
});
controls();
