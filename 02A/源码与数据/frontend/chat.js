const messages = document.querySelector('#messages');
const empty = document.querySelector('#empty');
const form = document.querySelector('#chat-form');
const prompt = document.querySelector('#prompt');
const send = document.querySelector('#send');
const reset = document.querySelector('#reset');
const theme = document.querySelector('#theme');
const example = document.querySelector('#example');
const temperature = document.querySelector('#temperature');
const temperatureValue = document.querySelector('#temperature-value');
const maxTokens = document.querySelector('#max-tokens');
const status = document.querySelector('#status');
const errorNotice = document.querySelector('#error');
const defaultStatus = status.textContent;
const historyKey = 'aiot-lab2-history';
let history = JSON.parse(localStorage.getItem(historyKey) ?? '[]');

function addMessage(role, content) {
  empty.hidden = true;
  const item = document.createElement('article');
  item.className = `message ${role}`;
  const name = document.createElement('h3');
  name.textContent = role === 'user' ? '你' : 'Qwen';
  const text = document.createElement('p');
  text.textContent = content;
  item.append(name, text);
  messages.append(item);
  messages.scrollTop = messages.scrollHeight;
  return text;
}

async function readReply(body, display) {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let pending = '';
  let reply = '';

  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) throw new Error('回复提前中断，请重试。');
      pending += decoder.decode(value, { stream: true });
      const lines = pending.split('\n');
      pending = lines.pop();

      for (const line of lines) {
        if (!line.startsWith('data:')) continue;
        const payload = line.slice(5).trim();
        if (payload === '[DONE]') return reply;
        const chunk = JSON.parse(payload);
        if (chunk.error) throw new Error(chunk.error.message);
        const delta = chunk.choices?.[0]?.delta?.content;
        if (delta) {
          reply += delta;
          display.textContent = reply;
          messages.scrollTop = messages.scrollHeight;
        }
      }
    }
  } finally {
    await reader.cancel().catch(() => {});
    reader.releaseLock();
  }
}

form.addEventListener('submit', async event => {
  event.preventDefault();
  const question = prompt.value.trim();
  if (!question || send.disabled) return;
  if (!maxTokens.reportValidity()) return;

  send.disabled = true;
  reset.disabled = true;
  errorNotice.hidden = true;
  prompt.value = '';
  status.textContent = '模型正在生成…';

  const userMessage = { role: 'user', content: question };
  const userText = addMessage('user', question);
  let modelText;
  try {
    const response = await fetch('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        messages: [...history, userMessage],
        temperature: Number(temperature.value),
        max_tokens: Number(maxTokens.value),
      }),
    });
    if (!response.ok) {
      const result = await response.json().catch(() => ({}));
      throw new Error(result.error ?? '请求失败，请检查本地服务。');
    }
    modelText = addMessage('assistant', '');
    const content = await readReply(response.body, modelText);
    if (!content.trim()) throw new Error('模型没有返回正文，请提高最大生成长度后重试。');
    history.push(userMessage, { role: 'assistant', content });
    localStorage.setItem(historyKey, JSON.stringify(history));
  } catch (error) {
    userText.parentElement.remove();
    modelText?.parentElement.remove();
    empty.hidden = history.length > 0;
    if (!prompt.value) prompt.value = question;
    errorNotice.textContent = error.message;
    errorNotice.hidden = false;
  } finally {
    status.textContent = defaultStatus;
    send.disabled = false;
    reset.disabled = false;
    prompt.focus();
  }
});

prompt.addEventListener('keydown', event => {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    form.requestSubmit();
  }
});
example.addEventListener('click', () => {
  prompt.value = example.textContent;
  prompt.focus();
});
temperature.addEventListener('input', () => {
  temperatureValue.value = temperature.value;
});
reset.addEventListener('click', () => {
  history = [];
  localStorage.removeItem(historyKey);
  messages.replaceChildren(empty);
  empty.hidden = false;
  errorNotice.hidden = true;
  prompt.value = '';
  prompt.focus();
});

function setTheme(mode) {
  document.documentElement.dataset.theme = mode;
  theme.textContent = mode === 'dark' ? '浅色模式' : '深色模式';
}

theme.addEventListener('click', () => {
  const mode = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
  setTheme(mode);
  localStorage.setItem('aiot-lab2-theme', mode);
});
setTheme(localStorage.getItem('aiot-lab2-theme') ?? 'light');
for (const message of history) addMessage(message.role, message.content);
