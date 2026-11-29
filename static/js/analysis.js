const insightButton = $('#insight');
const chatBox = $('#chat');
const chatInput = $('#msg');
const chatButtons = document.querySelectorAll('#chat-form button, #chips button');
const clearChat = $('#clear-chat');

const storageKeys = {insight: 'melek.ai.insight.v1', chat: 'melek.ai.chat.v1'};
const initial = {insight: {answer: '', scope: ''}, chat: {messages: []}};
const state = {...initial};
const inFlight = new Set();

function readSavedState(channel) {
  try {
    const saved = localStorage.getItem(storageKeys[channel]);
    state[channel] = saved ? JSON.parse(saved) : initial[channel];
  } catch { /* Halaman tetap bisa dipakai ketika penyimpanan browser tidak tersedia. */ }
}

function save(channel, value) {
  state[channel] = value;
  try { localStorage.setItem(storageKeys[channel], JSON.stringify(value)); } catch {}
  render(channel);
}

function render(channel) {
  const entry = state[channel];
  if (channel === 'insight') {
    if (insightButton) insightButton.disabled = Boolean(entry.job);
    $('#answer').textContent = entry.job ? 'Menganalisis…' : entry.answer;
    $('#answer').dataset.pending = Boolean(entry.job);
    $('#answer-scope').textContent = entry.scope ? 'Periode analisis · ' + entry.scope : '';
    return;
  }

  for (const control of chatButtons) control.disabled = Boolean(entry.job) || !insightButton;
  chatInput.disabled = !insightButton;
  clearChat.hidden = !entry.messages.length;
  clearChat.disabled = Boolean(entry.job);
  chatBox.replaceChildren(...entry.messages.map(({text, role}) => {
    const item = document.createElement('p');
    item.className = role === 'user' ? 'bubble me' : 'bubble';
    item.textContent = text;
    return item;
  }));
  $('#chat-progress').hidden = !entry.job;
  chatBox.scrollTop = chatBox.scrollHeight;
}

function makeJob(payload = {}) {
  const id = crypto.randomUUID().replaceAll('-', '');
  return {id, query: '?' + insightButton.dataset.filters, payload, submitted: false};
}

function finish(channel, result) {
  const entry = state[channel];
  if (channel === 'insight') {
    save(channel, {scope: entry.scope, answer: result.text});
    return;
  }
  const reply = {role: result.ok ? 'model' : 'error', text: result.text};
  save(channel, {messages: [...entry.messages, reply]});
}

async function resume(channel) {
  const job = state[channel].job;
  if (!job || inFlight.has(job.id)) return;
  inFlight.add(job.id);
  try {
    const result = job.submitted
      ? await api('/api/ai/jobs/' + job.id)
      : await api('/api/ai/' + channel + job.query, 'POST', {...job.payload, job_id: job.id});
    if (state[channel].job?.id !== job.id) return;
    if (!result.pending) finish(channel, result);
    else if (!job.submitted) save(channel, {...state[channel], job: {...job, submitted: true}});
  } catch (error) {
    if (state[channel].job?.id !== job.id) return;
    // Gangguan jaringan dapat pulih. Respons API 4xx berarti permintaan perlu diulang sendiri.
    if (error.status >= 400 && error.status < 500) finish(channel, {ok: false, text: error.message});
  } finally {
    inFlight.delete(job.id);
  }
}

function resumeAll() {
  if (document.hidden) return;
  for (const channel of Object.keys(state)) resume(channel);
}

function send(text) {
  text = text.trim();
  if (!text || !insightButton || state.chat.job) return;
  const messages = state.chat.messages;
  // Hanya pasangan pertanyaan dan jawaban yang berhasil dikirim sebagai konteks Gemini.
  const context = messages.flatMap((message, index) =>
    message.role === 'model' ? [messages[index - 1], message] : []);
  const question = {role: 'user', text};
  const job = makeJob({messages: [...context.slice(-24), question]});
  chatInput.value = '';
  save('chat', {messages: [...messages, question], job});
  resume('chat');
}

insightButton?.addEventListener('click', () => {
  const job = makeJob();
  save('insight', {answer: '', scope: insightButton.dataset.scope, job});
  resume('insight');
});
$('#chat-form').addEventListener('submit', event => {
  event.preventDefault();
  send(chatInput.value);
});
$('#chips').addEventListener('click', event => {
  if (event.target.matches('button')) send(event.target.textContent);
});
clearChat.addEventListener('click', () => {
  if (window.confirm('Hapus riwayat chat AI dari browser ini?')) {
    save('chat', {messages: []});
    chatInput.focus();
  }
});

function restore() {
  for (const channel of Object.keys(state)) {
    readSavedState(channel);
    render(channel);
  }
  resumeAll();
}
window.addEventListener('pageshow', restore);
window.addEventListener('storage', event => {
  if (event.key === null || Object.values(storageKeys).includes(event.key)) restore();
});
document.addEventListener('visibilitychange', resumeAll);
restore();
setInterval(resumeAll, 1200);
