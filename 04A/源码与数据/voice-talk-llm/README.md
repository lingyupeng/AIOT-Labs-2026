# 语音大模型交互实验

浏览器使用 MediaRecorder 录音，经 Socket.IO WebSocket 发送。Flask 用 FFmpeg 转成 16 kHz 单声道 PCM，Vosk 离线识别，Qwen3.5-2B 生成回复，macOS `say` 合成中文音频。回复文字先回传，音频合成后单独回传。项目在 macOS 26.6.2、Python 3.11.17 和 Chrome 实测。

## 启动

1. 在 AIOT 工作区根目录运行 `bash lab3/start-rag-server.sh`。如果实验三的 2B 服务已在 8080 运行，可直接复用。
2. 把 [Vosk 中文小模型](https://alphacephei.com/vosk/models) `vosk-model-small-cn-0.22` 解压到 `lab4/models/`。当前工作区已经放好。
3. 从 `lab4/voice-talk-llm` 运行下面的命令。内置 FFmpeg 随 Python 依赖安装，macOS 的中文音色默认用 Tingting。

```sh
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
python app.py
```

打开 [本地语音对话](http://127.0.0.1:5000)。点一次「录音」开始，说完再点「结束录音」。页面也支持文字发送、语速音量、手动回放和新对话。用 [健康接口](http://127.0.0.1:5000/health) 查看模型和离线识别是否就绪。

## 测试证据

`lab4/evidence/` 保存 Chrome 截图、三轮耗时 JSON、合成回复和固定输入音频。三轮语音测试把固定 WAV 配给 Chrome 的虚拟麦克风，经网页实际录制、上传和播放。权限拒绝通过独立浏览器测试上下文配置。断线页面通过独立 Flask 实例指向不可达的本地模型端口验证。

聊天记录只在当前浏览器本地保存，用于刷新后查看。模型上下文保存在当前 Socket.IO 连接，最多保留六轮，刷新后建立新连接；「新对话」同时清空历史和当前连接上下文。当前版本固定使用一个本地模型和一个系统合成音色。
