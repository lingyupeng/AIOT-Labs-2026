# 实验三：宋代山水画馆藏问答

用本地 Chroma 检索台北国立故宫博物院的馆藏档案，经由 OpenAI 兼容接口调用本地 Qwen3.5-2B。档案取自 [NPM-Artifacts-zh](https://doi.org/10.57967/hf/6329) 的 8 条记录，`data/` 中每份 TXT 都附有原始藏品链接。馆藏资料提供方为国立故宫博物院，台北。参见[馆方开放资料与授权](https://digitalarchive.npm.gov.tw/opendata/)。

## 启动和测试

在 `lab3` 目录运行 `bash start-rag-server.sh`。脚本默认复用实验二的 Mac 版 llama-server，从 `lab2/models/` 读取 [Qwen3.5-2B-Q4_K_M.gguf](https://modelscope.cn/models/unsloth/Qwen3.5-2B-GGUF)，在 `127.0.0.1:8080` 监听。可通过 `curl http://127.0.0.1:8080/v1/models` 验证。

在 TRAE 打开 `rag-agent` 目录，在终端执行：

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py build
python main.py query "郭熙《早春图》是哪一年创作的？本幅尺寸是多少？"
python main.py chat
```

首次建库会下载 Chroma 内置嵌入模型。语料变化后重新运行 `build`。查询带书名号时，先在 Chroma 内找标注了对应书名的档案，再用整句向量检索补足 Top K。终端输出召回片段、来源、每次匹配的距离、回答及总耗时。`chat` 支持连续提问，输入 `exit` 退出，各问题独立检索。

## 测试对照

用相同问题对比 `--prompt prompts/baseline.txt` 与默认提示词，检索配置保持一致。检索参数对照保持默认提示词，将 `--top-k` 改为 5。题目、预期答案和资料说明见[语料试样](../npm-sample/README.md)。
