# 实验二延伸 · Qwen3.5-0.8B LoRA

输出目录有可直接挂载的 lab2-lora.gguf、原生 adapter.safetensors、第一轮快照、训练日志与八题回答。Mac 使用 MLX 训练，未调用 CUDA / PEFT。开发使用 Codex。训练文件在原工作区 AIOT/extensions 下，压缩包省略原始 CSV、基座和运行环境。

## 本机复现

在 AIOT/extensions/lab2-ext-lora-finetune 下先激活 source ../.venv/bin/activate。直接执行 python compare.py 将依次启动基线和带适配器的服务，使用 127.0.0.1:18082，跑完自动退出。也可以运行以下命令接入实验二网页，按网页后端实际配置指定端口。

```sh
../../lab2/tools/llama-b12774/llama-server -m ../Qwen3.5-0.8B-Q8_0.gguf --lora output/lab2-lora.gguf --host 127.0.0.1 --port 18082 --alias lab2 -c 4096 --jinja --reasoning off
```

## 从头训练

使用 Apple Silicon 与 Python 3.12，pip install -r requirements.txt。将以下文件放到本项目的上一级目录。若在别处部署，compare.py 可通过 LLAMA_SERVER 和 GGUF 指定路径。

- ../hf/ 存放 https://modelscope.cn/models/Qwen/Qwen3.5-0.8B 的 config.json、tokenizer.json、tokenizer_config.json、chat_template.jinja、model.safetensors.index.json 和非量化权重分片。
- ../Qwen3.5-0.8B-Q8_0.gguf 取自 https://modelscope.cn/models/unsloth/Qwen3.5-0.8B-GGUF 。
- ../train.csv 来自 https://modelscope.cn/datasets/AI-ModelScope/alpaca-gpt4-data-zh 。依课程资料标注，Alpaca-GPT4-zh 仅作非商业教学使用。随附 JSONL 为按问答长度、中文字符和去重筛选后抽样、包装的 500 条，序号按行从 1 起算。

在副本执行以下命令，可避免覆盖本次实测。训练仅使用最后一个 Transformer 块的四个投影层；convert.py 按本模型映射，不适用于任意架构。

```sh
HF_HUB_OFFLINE=1 python -u train.py > output/train.log
python convert.py
python compare.py
```

原始训练采用两轮同一批数据，均值按批计算。output/epoch1.json 为第一轮挂载结果，baseline.json 与 finetuned.json 分别为未挂载和第二轮挂载结果。训练内四道题用于观察记忆与格式，不能视为独立测试集准确率。
