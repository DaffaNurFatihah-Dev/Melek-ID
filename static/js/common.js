const $ = sel => document.querySelector(sel);

async function api(url, method = 'GET', body, timeout = 8000) {
  const response = await fetch(url, {
    method, cache: 'no-store', signal: AbortSignal.timeout(timeout),
    headers: body ? {'Content-Type': 'application/json'} : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || 'Permintaan gagal. Coba lagi.');
  return data;
}

function syncDates(form) {
  const custom = form.elements.period.value === 'custom';
  for (const input of form.querySelectorAll('input[type=datetime-local]')) {
    input.disabled = !custom;
    input.required = custom;
    input.closest('label').hidden = !custom;
  }
}
document.querySelectorAll('select[name=period]').forEach(el => {
  el.addEventListener('change', () => syncDates(el.form));
});

function readBin(select) {
  select.closest('figure').querySelector('[data-reading]').textContent =
    select.selectedOptions[0].dataset.description;
}
document.querySelectorAll('[data-bins]').forEach(readBin);
document.addEventListener('change', e => {
  if (e.target.matches('[data-bins]')) {
    e.target.dataset.picked = 'true';
    readBin(e.target);
  }
});
document.addEventListener('click', e => {
  const slot = e.target.closest('.slot');
  if (slot) {
    const select = slot.closest('figure').querySelector('[data-bins]');
    select.selectedIndex = Number(slot.dataset.index);
    select.dataset.picked = 'true';
    select.closest('details').open = true;
    readBin(select);
  }
});

// Ulangi suara hanya setelah respons status baru. Putusnya koneksi juga memutus audio yang sedang diputar.
let audioContext, playing, lastSound = -Infinity, alarmSignature = '', pausedAlarm = false;
let currentStatus = null, watchdog;
function unlockAudio() {
  try {
    audioContext ||= new (window.AudioContext || window.webkitAudioContext)();
    if (audioContext.state === 'suspended') audioContext.resume().catch(() => {});
  } catch { /* Browser tanpa Web Audio masih dapat memakai file audio. */ }
}
document.addEventListener('pointerdown', unlockAudio, {once:true});
document.addEventListener('keydown', unlockAudio, {once:true});
function silence(includePreview = true) {
  if (playing && (includePreview || !playing.preview)) {
    playing.stop();
    playing = null;
  }
  alarmSignature = '';
  lastSound = -Infinity;
}

function playAlarm(a, preview = false) {
  silence();
  if (!a.alarm_volume) return;
  let stop;
  const done = () => { if (playing?.stop === stop) playing = null; };
  if (a.alarm_sound === 'custom' && a.alarm_file) {
    const el = new Audio('/alarm/' + encodeURIComponent(a.alarm_file));
    el.volume = a.alarm_volume / 100;
    stop = () => { el.pause(); el.currentTime = 0; };
    playing = {stop, preview};
    el.onended = done;
    el.play().catch(done);
    return;
  }
  const ctx = audioContext;
  if (!ctx || ctx.state !== 'running') return;
  const osc = ctx.createOscillator(), gain = ctx.createGain(), t = ctx.currentTime;
  const f = a.alarm_freq, v = Math.max(.0001, a.alarm_volume / 330);
  let length = .5;
  osc.connect(gain); gain.connect(ctx.destination);
  osc.frequency.value = f;
  gain.gain.setValueAtTime(v, t);
  if (a.alarm_sound === 'sirine') {
    length = .9; osc.type = 'sawtooth';
    osc.frequency.setValueAtTime(f*.7,t);
    osc.frequency.linearRampToValueAtTime(f*1.3,t+.45);
    osc.frequency.linearRampToValueAtTime(f*.7,t+length);
  } else if (a.alarm_sound === 'pulse') {
    length = .6; osc.type = 'square';
    for (let i=0; i<3; i++) {
      gain.gain.setValueAtTime(v,t+i*.2);
      gain.gain.setValueAtTime(.0001,t+i*.2+.1);
    }
  } else {
    gain.gain.exponentialRampToValueAtTime(.0001,t+length);
  }
  stop = () => { gain.disconnect(); try { osc.stop(); } catch {} };
  playing = {stop, preview};
  osc.onended = () => { osc.disconnect(); gain.disconnect(); done(); };
  osc.start(t); osc.stop(t+length);
}

function disconnected() {
  silence();
  currentStatus = null;
  window.onMonitorStatus?.(null);
}
async function poll() {
  try {
    const s = await api('/api/status', 'GET', null, 1800);
    currentStatus = s;
    clearTimeout(watchdog);
    watchdog = setTimeout(disconnected, 2600);
    const a = s.alarm;
    if (s.running && s.status === 'NGANTUK' && a.alarm_enabled && !pausedAlarm) {
      const signature = JSON.stringify(a);
      const next = performance.now();
      if (alarmSignature !== signature || (!playing && next-lastSound >= a.alarm_interval_ms)) {
        playAlarm(a); lastSound = next; alarmSignature = signature;
      }
    } else silence(false);
    window.onMonitorStatus?.(s);
  } catch { disconnected(); }
  setTimeout(poll, 450);
}
window.addEventListener('offline', disconnected);
window.addEventListener('pagehide', () => { pausedAlarm = true; silence(); clearTimeout(watchdog); });
window.addEventListener('pageshow', () => { pausedAlarm = false; });
setTimeout(poll, 0);
