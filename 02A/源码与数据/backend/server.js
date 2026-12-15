const express = require('express');
const path = require('node:path');
const { Readable } = require('node:stream');
const { pipeline } = require('node:stream/promises');

const app = express();
const host = '127.0.0.1';
const port = 3001;
const upstream = 'http://127.0.0.1:8080';
const model = 'qwen3.5-0.8b';

app.use(express.json());
app.use(express.static(path.join(__dirname, '../frontend')));

app.post('/api/chat', async (req, res) => {
  const { messages, temperature = 0.7, max_tokens = 256 } = req.body;
  const abort = new AbortController();
  res.once('close', () => abort.abort());

  let response;
  try {
    response = await fetch(upstream + '/v1/chat/completions', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ model, messages, temperature, max_tokens, stream: true }),
      signal: abort.signal,
    });
  } catch {
    if (!res.destroyed) {
      res.status(502).json({ error: '模型服务未连接。请启动端口 8080 上的 llama-server 后重试。' });
    }
    return;
  }

  if (!response.ok) {
    const result = await response.json().catch(() => ({}));
    res.status(502).json({ error: result.error?.message ?? '模型服务返回错误，请查看终端日志。' });
    return;
  }

  res.set({
    'Content-Type': 'text/event-stream; charset=utf-8',
    'Cache-Control': 'no-cache',
  });
  res.flushHeaders();
  try {
    await pipeline(Readable.fromWeb(response.body), res);
  } catch (error) {
    if (!abort.signal.aborted) console.error(error.message);
  }
});

app.listen(port, host, error => {
  if (error) throw error;
  console.log(`聊天网页运行在 http://${host}:${port}`);
});
