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

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")
LLAMA_API = os.getenv("LLAMA_API_BASE", "http://127.0.0.1:8080/v1").rstrip("/")
LLAMA_MODEL = os.getenv("LLAMA_MODEL", "qwen3.5-2b")
MODEL_DIRECTORY = ROOT / os.getenv("VOSK_MODEL", "../models/vosk-model-small-cn-0.22")
VOICE = os.getenv("TTS_VOICE", "Tingting")
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
MAX_AUDIO_SECONDS = 30
SAMPLE_RATE = 16_000

app = Flask(__name__)
socketio = SocketIO(app, async_mode="threading", max_http_buffer_size=6_000_000)
SetLogLevel(-1)
speech_model = Model(str(MODEL_DIRECTORY)) if MODEL_DIRECTORY.is_dir() else None


@dataclass
class Conversation:
    messages: list = field(default_factory=list)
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


def model_reply(messages, text):
    response = requests.post(
        f"{LLAMA_API}/chat/completions",
        json={
            "model": LLAMA_MODEL,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "你是中文语音助手。理解语音转写可能有同音字，按句意直接回答。"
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


def synthesize(reply, rate):
    spoken = re.sub(r"[*#`]", "", reply)
    with tempfile.TemporaryDirectory(prefix="lab4-tts-") as directory:
        output = Path(directory) / "speech.aiff"
        run_audio(
            ["/usr/bin/say", "-v", VOICE, "-r", str(rate), "-o", str(output), "-f", "-"],
            source=spoken.encode("utf-8"),
        )
        mp3 = run_audio([
            FFMPEG, "-hide_banner", "-loglevel", "error", "-i", str(output),
            "-ac", "1", "-codec:a", "libmp3lame", "-f", "mp3", "pipe:1",
        ])
    if len(mp3) < 1000:
        raise ValueError("系统语音引擎没有生成音频。")
    return base64.b64encode(mp3).decode("ascii")


@app.get("/")
def index():
    return render_template("index.html")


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
def reset_conversation():
    state = conversations[request.sid]
    with state.lock:
        state.messages.clear()
    return {"ok": True}


def process_message(data, kind):
    started = time.perf_counter()
    state = conversations[request.sid]
    if not state.lock.acquire(blocking=False):
        emit("process_error", {"message": "当前回复仍在处理中。"})
        return
    try:
        timings = {}
        if kind == "voice":
            text = recognize(data.get("audio"))
            timings["recognition"] = elapsed(started)
            emit("speech_recognition", {"text": text, "timing": timings["recognition"]})
        else:
            text = str(data.get("text", "")).strip()
        if not text or len(text) > 1000:
            raise ValueError("请发送 1 至 1000 字以内的消息。")
        stage = time.perf_counter()
        reply = model_reply(state.messages, text)
        timings["model"] = elapsed(stage)
        state.messages.extend(({"role": "user", "content": text}, {"role": "assistant", "content": reply}))
        state.messages[:] = state.messages[-12:]
        emit("llm_response", {"text": reply, "model": LLAMA_MODEL})
        stage = time.perf_counter()
        rate = max(100, min(260, int(data.get("rate", 175))))
        try:
            audio = synthesize(reply, rate)
        except (OSError, subprocess.SubprocessError, ValueError):
            emit("process_error", {"message": "语音合成失败，文字回复已保留。"})
            return
        timings["tts"] = elapsed(stage)
        timings["server_total"] = elapsed(started)
        emit("tts_audio", {"audio": audio, "mime": "audio/mpeg", "timings": timings})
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
