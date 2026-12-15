import base64
import binascii
import io
import json
import os
import re
import subprocess
import tempfile
import time
import wave
from array import array
from dataclasses import dataclass, field
from pathlib import Path
from threading import Lock

import imageio_ffmpeg
import requests
from dotenv import load_dotenv
from flask import Flask, render_template, request
from flask_socketio import SocketIO, emit
from vosk import KaldiRecognizer, Model, SetLogLevel

from roles import DEFAULT_ROLE, EMOTIONS, PREVIEW_TEXT, ROLES, speech_profile

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")
LLAMA_API = os.getenv("LLAMA_API_BASE", "http://127.0.0.1:8080/v1").rstrip("/")
LLAMA_MODEL = os.getenv("LLAMA_MODEL", "qwen3.5-2b")
MODEL_DIRECTORY = ROOT / os.getenv("VOSK_MODEL", "../models/vosk-model-small-cn-0.22")
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
MAX_AUDIO_SECONDS = 30
SAMPLE_RATE = 16_000

app = Flask(__name__)
socketio = SocketIO(app, async_mode="threading", max_http_buffer_size=6_000_000)
SetLogLevel(-1)
speech_model = Model(str(MODEL_DIRECTORY)) if MODEL_DIRECTORY.is_dir() else None


@dataclass
class Conversation:
    role_histories: dict = field(default_factory=dict)
    lock: Lock = field(default_factory=Lock)


conversations = {}


def elapsed(start):
    return round((time.perf_counter() - start) * 1000)


def run_audio(command, *, source=None):
    return subprocess.run(
        command, input=source, capture_output=True, check=True, timeout=25
    ).stdout


def recognize(encoded):
    if speech_model is None:
        raise ValueError("未找到 Vosk 中文模型，文本对话仍可使用。")
    if not isinstance(encoded, str) or len(encoded) > 5_500_000:
        raise ValueError("录音过长或格式无效，请重新录制。")
    try:
        data = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error) as error:
        raise ValueError("录音格式无效，请重新录制。") from error
    wav = run_audio([
        FFMPEG, "-hide_banner", "-loglevel", "error", "-i", "pipe:0", "-vn",
        "-t", str(MAX_AUDIO_SECONDS), "-ac", "1", "-ar", str(SAMPLE_RATE),
        "-c:a", "pcm_s16le", "-f", "wav", "pipe:1",
    ], source=data)
    with wave.open(io.BytesIO(wav), "rb") as audio:
        pcm = audio.readframes(MAX_AUDIO_SECONDS * SAMPLE_RATE)
    samples = array("h")
    samples.frombytes(pcm)
    frame_size = 480
    if not any(
        sum(value * value for value in samples[i:i + frame_size]) > 180**2 * frame_size
        for i in range(0, len(samples), frame_size)
    ):
        raise ValueError("没有检测到明显语音，请靠近麦克风后重试。")
    recognizer = KaldiRecognizer(speech_model, SAMPLE_RATE)
    parts = []
    for offset in range(0, len(pcm), 6400):
        if recognizer.AcceptWaveform(pcm[offset:offset + 6400]):
            parts.append(json.loads(recognizer.Result()).get("text", ""))
    parts.append(json.loads(recognizer.FinalResult()).get("text", ""))
    text = "".join("".join(parts).split())
    if not text:
        raise ValueError("没有识别出文字，请说得慢一点再试。")
    return text


def model_reply(role_id, messages, text):
    response = requests.post(
        f"{LLAMA_API}/chat/completions",
        json={
            "model": LLAMA_MODEL,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        ROLES[role_id]["prompt"] + "理解语音转写可能有同音字，按句意直接回答。"
                        "只有用户在本角色对话中明确提供姓名时，才复述用户姓名；否则说不知道。"
                        "简单事实题只说答案，不加题目没有要求的否定或推测。"
                        "用简短口语，通常不超过两句话，不用 Markdown。"
                    ),
                },
                *messages,
                {"role": "user", "content": text},
            ],
            "temperature": 0.1,
            "seed": 42,
            "max_tokens": 160,
        },
        timeout=(3, 45),
    )
    response.raise_for_status()
    reply = response.json()["choices"][0]["message"]["content"].strip()
    if not reply:
        raise ValueError("模型没有生成可读回复，请再试一次。")
    return reply


def synthesize(reply, profile):
    spoken = re.sub(r"[*#`]", "", reply)
    role_id = profile["role"]
    voice = ROLES[role_id]["voice"]
    if role_id == DEFAULT_ROLE:
        voice = os.getenv("TTS_VOICE", voice)
    ratio = 2 ** (profile["pitch"] / 12)
    with tempfile.TemporaryDirectory(prefix="lab4-tts-") as directory:
        output = Path(directory) / "speech.aiff"
        run_audio(
            ["/usr/bin/say", "-v", voice, "-r", str(profile["rate"]), "-o", str(output), "-f", "-"],
            source=spoken.encode("utf-8"),
        )
        mp3 = run_audio([
            FFMPEG, "-hide_banner", "-loglevel", "error", "-i", str(output),
            "-af", f"aresample=24000,asetrate={round(24000 * ratio)},aresample=24000,atempo={1 / ratio:.6f}",
            "-ac", "1", "-codec:a", "libmp3lame", "-f", "mp3", "pipe:1",
        ])
    if len(mp3) < 1000:
        raise ValueError("系统语音引擎没有生成音频。")
    return base64.b64encode(mp3).decode("ascii")


@app.get("/")
def index():
    public_roles = {
        key: {field: role[field] for field in ("name", "description", "theme", "rate")}
        for key, role in ROLES.items()
    }
    return render_template(
        "index.html", roles=public_roles, default_role=DEFAULT_ROLE,
        emotions={key: value[0] for key, value in EMOTIONS.items()},
    )


@app.get("/health")
def health():
    try:
        response = requests.get(f"{LLAMA_API}/models", timeout=1.5)
        response.raise_for_status()
        ready = any(model["id"] == LLAMA_MODEL for model in response.json()["data"])
    except (requests.RequestException, KeyError, ValueError):
        ready = False
    return {"model_ready": ready, "model": LLAMA_MODEL, "asr_ready": speech_model is not None}


@socketio.on("connect")
def connect():
    conversations[request.sid] = Conversation()


@socketio.on("disconnect")
def disconnect():
    conversations.pop(request.sid, None)


@socketio.on("reset_conversation")
def reset_conversation(data=None):
    state = conversations[request.sid]
    with state.lock:
        state.role_histories.pop(selected_role(data or {}), None)
    return {"ok": True}


def selected_role(data):
    role_id = data.get("role", DEFAULT_ROLE)
    return role_id if isinstance(role_id, str) and role_id in ROLES else DEFAULT_ROLE


@socketio.on("preview_voice")
def preview_voice(data):
    try:
        profile = speech_profile(selected_role(data), PREVIEW_TEXT, data.get("emotion"), data.get("rate"))
        audio = synthesize(PREVIEW_TEXT, profile)
        emit("preview_audio", {"audio": audio, "mime": "audio/mpeg", "speech": profile})
    except (OSError, subprocess.SubprocessError, ValueError):
        emit("process_error", {"message": "试听音频生成失败，请检查系统中文音色。"})


def process_message(data, kind):
    started = time.perf_counter()
    state = conversations[request.sid]
    if not state.lock.acquire(blocking=False):
        emit("process_error", {"message": "当前回复仍在处理中。"})
        return
    try:
        role_id = selected_role(data)
        messages = state.role_histories.setdefault(role_id, [])
        timings = {}
        if kind == "voice":
            text = recognize(data.get("audio"))
            timings["recognition"] = elapsed(started)
            emit("speech_recognition", {"text": text, "timing": timings["recognition"], "role": role_id})
        else:
            text = str(data.get("text", "")).strip()
        if not text or len(text) > 1000:
            raise ValueError("请发送 1 至 1000 字以内的消息。")
        stage = time.perf_counter()
        reply = model_reply(role_id, messages, text)
        timings["model"] = elapsed(stage)
        messages.extend(({"role": "user", "content": text}, {"role": "assistant", "content": reply}))
        messages[:] = messages[-8:]
        stage = time.perf_counter()
        profile = speech_profile(role_id, reply, data.get("emotion"), data.get("rate"))
        emit("llm_response", {"text": reply, "model": LLAMA_MODEL, "speech": profile})
        try:
            audio = synthesize(reply, profile)
        except (OSError, subprocess.SubprocessError, ValueError):
            emit("process_error", {"message": "语音合成失败，文字回复已保留。"})
            return
        timings["tts"] = elapsed(stage)
        timings["server_total"] = elapsed(started)
        emit("tts_audio", {"audio": audio, "mime": "audio/mpeg", "timings": timings, "speech": profile})
    except requests.RequestException:
        emit("process_error", {"message": "本地模型连接失败，请确认 llama-server 正在运行。"})
    except (OSError, subprocess.SubprocessError):
        emit("process_error", {"message": "录音转码失败，请重新录制。"})
    except ValueError as error:
        emit("process_error", {"message": str(error)})
    finally:
        state.lock.release()


@socketio.on("text_message")
def text_message(data):
    process_message(data, "text")


@socketio.on("voice_message")
def voice_message(data):
    process_message(data, "voice")


if __name__ == "__main__":
    socketio.run(app, host="127.0.0.1", port=int(os.getenv("FLASK_PORT", "5000")), allow_unsafe_werkzeug=True)
