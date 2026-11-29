const conversation = [];
const insight = $('#insight');
if (insight) insight.onclick = async () => {
  insight.disabled = true;
  $('#answer').textContent = 'Menganalisis…';
  try { $('#answer').textContent = (await api('/api/ai/insight'+location.search,'POST',null,50000)).text; }
  catch { $('#answer').textContent = 'Analisis belum dapat dimuat. Coba lagi.'; }
  finally { insight.disabled = false; }
};
function bubble(text, me) {
  const item = document.createElement('p');
  item.className = me ? 'bubble me' : 'bubble';
  item.textContent = text;
  $('#chat').appendChild(item);
  item.scrollIntoView({block:'nearest'});
}
let sending = false;
async function send(text) {
  if (sending || !text.trim() || !insight) return;
  sending = true;
  const buttons = document.querySelectorAll('#chat-form button,#chips button');
  buttons.forEach(b => b.disabled = true);
  $('#msg').value = ''; bubble(text,true);
  conversation.push({role:'user',text});
  try {
    const r = await api('/api/ai/chat'+location.search,'POST',{messages:conversation},50000);
    bubble(r.text,false);
    if (r.ok) conversation.push({role:'model',text:r.text});
    else conversation.pop();
  } catch { conversation.pop(); bubble('Jawaban belum dapat dimuat. Coba lagi.',false); }
  finally { sending = false; buttons.forEach(b => b.disabled = false); }
}
$('#chat-form').onsubmit = e => { e.preventDefault(); send($('#msg').value); };
$('#chips').onclick = e => { if (e.target.matches('button')) send(e.target.textContent); };
