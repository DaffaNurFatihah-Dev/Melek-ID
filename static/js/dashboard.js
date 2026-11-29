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
  $('#camera-error').textContent = s ? s.error : 'Status kamera belum dapat diperbarui.';
  $('#toggle').textContent = s?.running ? 'Berhenti pantau' : 'Mulai pantau';
  $('#toggle').disabled = busy || !s;
  $('#enable-audio').hidden = !(s?.running && s.alarm.alarm_enabled && audioContext?.state !== 'running');
  const session = s?.session || null;
  if (session !== feed) {
    feed = session;
    $('#video').hidden = !session;
    if (session) $('#video').src = '/video_feed?t='+Date.now();
    else $('#video').removeAttribute('src');
  }
  $('#placeholder').textContent = session ? '' : s?.running ? labels[s.status] : 'Kamera belum aktif';
};
$('#enable-audio').onclick = unlockAudio;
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
