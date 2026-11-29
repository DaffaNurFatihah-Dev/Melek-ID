const $ = sel => document.querySelector(sel);

const navToggle = $('#nav-toggle');
function setNavigation(compact) {
  document.documentElement.dataset.navCompact = compact;
  const label = compact ? 'Lebarkan sidebar' : 'Ciutkan sidebar';
  navToggle.setAttribute('aria-expanded', !compact);
  navToggle.setAttribute('aria-label', label);
  navToggle.title = label;
  navToggle.querySelector('.nav-label').textContent = label;
}
navToggle.hidden = false;
setNavigation(document.documentElement.dataset.navCompact === 'true');
navToggle.addEventListener('click', () => {
  const compact = navToggle.getAttribute('aria-expanded') === 'true';
  setNavigation(compact);
  try { localStorage.setItem('melek.nav.compact', compact); } catch {}
});
window.addEventListener('storage', event => {
  if (event.key === 'melek.nav.compact') setNavigation(event.newValue === 'true');
});

async function api(url, method = 'GET', body, timeout = 8000) {
  const response = await fetch(url, {
    method, cache: 'no-store', signal: AbortSignal.timeout(timeout),
    headers: body ? {'Content-Type': 'application/json'} : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await response.json();
  if (!response.ok) {
    const error = new Error(data.error || 'Permintaan gagal. Coba lagi.');
    error.status = response.status;
    throw error;
  }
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
let currentStatus = null, watchdog, audioBlocked = false;
function setAudioBlocked(blocked) {
  if (audioBlocked === blocked) return;
  audioBlocked = blocked;
  window.onAlarmAudioBlocked?.(blocked);
}
function unlockAudio() {
  try {
    audioContext ||= new (window.AudioContext || window.webkitAudioContext)();
    if (audioContext.state === 'suspended') audioContext.resume().then(() => {
      if (audioBlocked && currentStatus?.running) {
        setAudioBlocked(false);
        alarmSignature = '';
      }
    }).catch(() => {});
  } catch { /* Browser tanpa Web Audio masih dapat memakai file audio. */ }
}
function prepareAlarmAudio() {
  unlockAudio();
  if (audioBlocked && currentStatus) {
    alarmSignature = '';
    updateAlarm(currentStatus);
  }
}
document.addEventListener('pointerdown', unlockAudio, {capture:true});
document.addEventListener('click', prepareAlarmAudio, {capture:true});
document.addEventListener('keydown', prepareAlarmAudio, {capture:true});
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
    el.play().then(() => {
      if (playing?.stop === stop) setAudioBlocked(false);
    }).catch(error => {
      if (playing?.stop === stop && error.name === 'NotAllowedError') setAudioBlocked(true);
      done();
    });
    return;
  }
  const ctx = audioContext;
  if (!ctx || ctx.state !== 'running') {
    if (!preview) setAudioBlocked(true);
    return;
  }
  setAudioBlocked(false);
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
  setAudioBlocked(false);
  currentStatus = null;
  window.onMonitorStatus?.(null);
}
function updateAlarm(s) {
  const alarm = s.alarm;
  if (s.running && alarm.alarm_enabled && !pausedAlarm) {
    if (!audioContext) unlockAudio();
    if (s.status === 'NGANTUK') {
      const signature = JSON.stringify(alarm);
      const next = performance.now();
      if (alarmSignature !== signature || (!playing && next - lastSound >= alarm.alarm_interval_ms)) {
        playAlarm(alarm);
        lastSound = next;
        alarmSignature = signature;
      }
      return;
    }
  }
  silence(false);
  setAudioBlocked(false);
}
async function poll() {
  try {
    const s = await api('/api/status', 'GET', null, 1800);
    currentStatus = s;
    clearTimeout(watchdog);
    watchdog = setTimeout(disconnected, 2600);
    updateAlarm(s);
    window.onMonitorStatus?.(s);
  } catch { disconnected(); }
  setTimeout(poll, 450);
}
window.addEventListener('offline', disconnected);
window.addEventListener('pagehide', () => { pausedAlarm = true; silence(); clearTimeout(watchdog); });
window.addEventListener('pageshow', () => { pausedAlarm = false; });
setTimeout(poll, 0);
