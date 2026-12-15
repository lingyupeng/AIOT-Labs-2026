# 见微 · Lab 5 本地多模态问答与视觉工具

网页在 http://127.0.0.1:5055 ，模型接口在 http://127.0.0.1:18085/v1 。使用 Codex 开发，在 Apple M4、macOS 26.6.2、Python 3.12 与 llama.cpp b12774 上联调。主实验和延伸实验共用项目。主实验与延伸实验分别提交独立报告。

## 在原工作区运行

打开终端进入 AIOT/lab5/project。依赖和模型已经保存在这台 Mac 上。分两个终端启动，各自用 Ctrl+C 停止。

```sh
sh serve.sh gpu
```

```sh
source ../.venv/bin/activate
python app.py
```

待服务就绪后打开网页。直接载入实验图，选择 Tiny，先不勾选 Agent，输入“最右下角的六位数字是什么？只答数字。”然后勾选 Agent 再发一次。检查返回框和缩略图。另一个演示问题为“工具模式：先连续执行三次 enhance，之后停止。问题：左上角有几个红色圆形？只答数字。”

## 解压后在其他机器运行

1. 进入 project，执行 `python3.12 -m venv ../.venv`，激活环境，执行 `python -m pip install -r requirements.txt`。FFmpeg 由 imageio-ffmpeg 提供。Whisper medium 首次使用需要下载权重，已有文件可以放在 ~/.cache/whisper/medium.pt。
2. 从 https://modelscope.cn/models/unsloth/Qwen3-VL-2B-Instruct-GGUF 下载 Qwen3-VL-2B-Instruct-Q4_K_M.gguf 和 mmproj-F16.gguf，放到 project 的同级目录 models。两者必须来自匹配的模型仓库。
3. 从 https://github.com/ggml-org/llama.cpp/releases/tag/b12774 获取适配平台的 llama-server。使用 `LLAMA_SERVER=/实际路径/llama-server sh serve.sh gpu` 启动。无 GPU 时使用 `sh serve.sh cpu`，设置相同环境变量。Windows 可在对应环境中直接运行 serve.sh 内的等价命令。应用端执行 python app.py。
4. .env 只有本机配置，没有密钥。演示为带中文字幕的静音浏览器录屏，使用预录语音作为 Chrome 测试麦克风输入。

## 复现实测

请在副本中复测，测试脚本会重写同名证据。使用 project 作当前目录。实际输入为 samples/card.png、card.jpg 与十个 WAV。fixture.py、make_inputs.py 为 macOS 样本生成脚本，平常直接使用随包文件。

- 启动 GPU 服务与 Flask 后执行 python test_size_options.py，预热一次，测四档各三次。停止 GPU 服务，保留 Flask，启动 sh serve.sh cpu，执行 python test_model_selection.py 向 test_report.csv 追加三行。两个脚本通过 serve.sh 写入的 PID 读取模型进程资源，CPU 百分比允许超过 100%。
- 切回 GPU，依次执行 python test_api.py、python test_voice.py、python test_voice_image_flow.py。清晰和 15 dB 白噪声两组各五条，合成语音不代表真人环境。voice-base.json 为初版对照，voice.json 为 medium。flow.json 为直接与修改提示词的对照，flow-agent.json 为原始转写加工具。
- python test_agent.py 保存逐题耗时及图片轨迹。initial.json、tight.json、agent.json 依次对应提示词建议、首轮强制选工具、增加留边。前两个是迭代阶段的历史记录。五题人工判定，数字与编号完整匹配，颜色与左右关系按语义判定。test_tools.py 单测三种图像操作。
- python test_guard.py 注入固定动作验证越界、非法工具及步数上限。python test_limit.py 和 python try_limit.py 由模型真实生成动作，两种提问分别见 limit.json、limit2.json。三次增强的简答示例见 cap-clean.png。
- python test_ui.py 使用本机 Chrome 和 Playwright 走录音、预览、问答与离线提示。stopped.json 是停掉 llama-server 后单独发送请求的记录。record.py 为录屏脚本，需 Playwright 的 FFmpeg 组件。成片可直接播放，无需运行脚本。

## 已知限制

样本为一张自制图，五题共用布局，留边参数根据本图调整。Agent 只在手动开启时首步强制选工具，之后可决定继续或结束。坐标相对当前视图，裁错区域后无法通过继续放大找回已丢失的内容。普通模式的图文联合测试仍有计数误差。异步任务随进程退出而清空。
