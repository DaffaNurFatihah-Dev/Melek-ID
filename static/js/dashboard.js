const labels = {
  NONAKTIF:'Kamera nonaktif', MEMULAI:'Membuka kamera…', MENUNGGU_FRAME:'Menunggu gambar',
  TIDAK_ADA_WAJAH:'Wajah tidak terlihat', NORMAL:'Wajah terpantau', MENUTUP:'Mata menutup',
  MEMBUKA:'Mulut membuka', NGANTUK:'Indikasi kantuk', MENGUAP:'Menguap',
};
const number = (n, digits) => n == null ? '—' : n.toLocaleString('id-ID', {
  minimumFractionDigits:digits, maximumFractionDigits:digits,
});
function clock(seconds) {
  const n = Math.floor(seconds);
  return [Math.floor(n/3600),Math.floor(n/60)%60,n%60].map(v => String(v).padStart(2,'0')).join(':');
}
let feed = null, busy = false;
const cameraFrame = $('#camera-frame');
const fullscreenButton = $('#camera-fullscreen');
let fullscreenError = '';

fullscreenButton?.addEventListener('click', async () => {
  fullscreenError = '';
  try {
    if (document.fullscreenElement === cameraFrame) await document.exitFullscreen();
    else await cameraFrame.requestFullscreen();
  } catch {
    fullscreenError = 'Mode layar penuh tidak tersedia di browser ini.';
  }
});
if (fullscreenButton) {
  document.addEventListener('fullscreenchange', () => {
    fullscreenButton.textContent = document.fullscreenElement === cameraFrame
      ? 'Keluar dari layar penuh' : 'Layar penuh';
  });
}

window.onMonitorStatus = s => {
  currentStatus = s;
  $('#status').textContent = s ? labels[s.status] : 'Koneksi terputus';
  $('#status').dataset.tone = s?.status === 'NGANTUK' ? 'danger' :
    ['MENGUAP','MENUTUP','MEMBUKA'].includes(s?.status) ? 'warn' : '';
  const reasons = [];
  if (s?.eye_seconds || s?.status === 'MENUTUP') reasons.push('Mata tertutup ' + number(s.eye_seconds,1) + ' detik');
  if (s?.mouth_seconds || s?.status === 'MEMBUKA') reasons.push('Mulut terbuka ' + number(s.mouth_seconds,1) + ' detik');
  $('#reason').textContent = reasons.join(' · ');
  $('#elapsed').textContent = s?.session ? clock(s.durasi) : '—';
  $('#ear').textContent = number(s?.ear,3);
  $('#mar').textContent = number(s?.mar,3);
  $('#camera-error').textContent = s ? s.error || fullscreenError : 'Status kamera belum dapat diperbarui.';
  $('#toggle').textContent = s?.running ? 'Berhenti pantau' : 'Mulai pantau';
  $('#toggle').disabled = busy || !s;
  const session = s?.session || null;
  if (session !== feed) {
    feed = session;
    $('#video').hidden = !session;
    if (fullscreenButton) fullscreenButton.hidden = !session || !document.fullscreenEnabled;
    if (session) $('#video').src = '/video_feed?t='+Date.now();
    else {
      $('#video').removeAttribute('src');
      fullscreenError = '';
      if (cameraFrame && document.fullscreenElement === cameraFrame) document.exitFullscreen().catch(() => {});
    }
  }
  $('#placeholder').hidden = Boolean(session);
  if (!session) $('#placeholder').textContent = s?.running ? labels[s.status] : 'Kamera belum aktif';
};
window.onAlarmAudioBlocked = blocked => { $('#alarm-note').hidden = !blocked; };
$('#toggle').onclick = async () => {
  const stopping = currentStatus?.running;
  busy = true; $('#toggle').disabled = true;
  if (stopping) { pausedAlarm = true; silence(); }
  try {
    await api(stopping ? '/api/stop' : '/api/start', 'POST');
    window.onMonitorStatus(await api('/api/status'));
    await refreshTrend();
  } catch (err) { $('#camera-error').textContent = err.message; }
  finally { busy = false; pausedAlarm = false; $('#toggle').disabled = false; }
};
