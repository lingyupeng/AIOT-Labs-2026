# 实验二 本地大模型聊天网页

开发与联调使用 Codex。浏览器打开 Express 提供的前端，聊天请求由 Express 流式转发给本机的 llama-server。

## 启动

- Node.js 22 或更新版本。
- 从 [llama.cpp 官方发行页](https://github.com/ggml-org/llama.cpp/releases) 准备 llama-server。
- 从 [Unsloth 模型页](https://huggingface.co/unsloth/Qwen3.5-0.8B-GGUF/blob/main/Qwen3.5-0.8B-Q4_K_M.gguf) 下载单个 GGUF 文件，放入项目根目录的 `models/`。

在本项目根目录启动模型服务。如果使用预编译包，将命令开头的 `llama-server` 换成解压后的可执行文件路径。这台 Mac 的项目副本可直接用 `./tools/llama-b12774/llama-server`。

```sh
llama-server -m models/Qwen3.5-0.8B-Q4_K_M.gguf --alias qwen3.5-0.8b \
  --host 127.0.0.1 --port 8080 -c 4096 --jinja --reasoning off
```

另开一个终端，在本项目根目录运行以下命令。打开浏览器访问 <http://127.0.0.1:3001>。

```sh
npm ci --prefix backend
npm start --prefix backend
```

网页附带已经构建好的 CSS。修改 Tailwind 样式后，可运行 `npm ci --prefix frontend` 和 `npm run build --prefix frontend` 重新生成。

## 复现实验

1. 打开 <http://127.0.0.1:8080> 验证模型直连。用 `curl http://127.0.0.1:8080/v1/models` 查询模型列表。向 `/v1/chat/completions` 发送非流式请求可检查正文和 `usage`。
2. 在 3001 的网页发送“介绍一下量子计算”，观察回复逐段显示。接着问“它的应用场景有哪些？”。
3. 分别新建对话，将随机性设为 0.1 和 0.9，使用相同的最大生成长度，各发一次“列出 3 个 Python 基础语法”。
4. 用 Ctrl+C 停掉 llama-server，保持 Express 运行，再发消息并查看错误提示。
5. 恢复服务后完成一轮对话并刷新网页，验证本地聊天记录恢复。点击“新对话”清空记录。

## 文件

- `frontend/index.html` 聊天页面与推理设置。
- `frontend/styles.css` 响应式布局和深浅色主题。
- `frontend/chat.js` 多轮历史、SSE 解码、界面更新和本地记录。
- `backend/server.js` Express 静态文件服务、请求代理和 SSE 转发。
