# 实验三延伸 · 馆藏与本地推理三路对照

直接打开 results/compare.html 可浏览五道题的完整回答。results/q1.png 至 q5.png 是此页的浏览器截图。results/comparison.md 为逐题原文，records.json 保留命中实体、来源、召回条数、耗时和结束原因。graph/graph.json 由本次实验生成，未手工修正。报告第 2 页记录抽查。

## 环境与运行

原工作区在 AIOT/extensions/rag-agent-ext 执行，已有 ../.venv。在另一终端运行下列第一条命令。独立解压时自行准备 llama.cpp b12774 与 Qwen3.5-2B-Q4_K_M.gguf，以别名 qwen3.5-2b、上下文 4096、--jinja --reasoning off 启动 18083 端口，或设置 LLM_BASE_URL 指向实际 /v1 接口。

```sh
RAG_PORT=18083 bash ../../lab3/start-rag-server.sh
source ../.venv/bin/activate
python main_ext.py wiki "llama.cpp 常用启动参数有哪些？"
python main_ext.py graph-build
python main_ext.py graph "郭熙《早春图》的本幅尺寸和质地是什么？"
python main_ext.py graph-global "这份知识库覆盖了哪些主题？"
python main_ext.py vector "什么是量子纠缠？"
python main_ext.py compare
python hybrid.py
```

独立环境使用 Python 3.12，pip install -r requirements.txt。向量分支默认使用实验三 Chroma 缓存中的 all-MiniLM-L6-v2 ONNX，可用 MINILM_DIR 指向含 model.onnx 和 tokenizer.json 的本地目录。evaluate.py 需要 Playwright 和 Chrome，只读取 records.json，不再次调用模型。重建会覆盖同名记录，保留主测请复制目录再执行。

## 证据来源

八份馆藏文本取自主实验的 NPM-Artifacts-zh 选录，资料提供方为台北国立故宫博物院，链接见源文件与 https://doi.org/10.57967/hf/6329 。课程笔记 course-1 与 course-2 依据既有项目 README、main.py 和启动脚本整理。不同路径在相同知识库上运行。向量检索按主实验规则优先完整书名，余弦排名补齐至三个；图检索按问题类型进入局部或社区路径。比较脚本用题库标注路由，未实现自动题型分类。
