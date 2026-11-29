"""Ambang tetap deteksi dan preferensi antarmuka Melek id."""
import json
import os
from pathlib import Path
from threading import RLock

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
MODEL = DATA / "models" / "face_landmarker.task"

# Rasio tanpa satuan. Nilai lebih tinggi membuat lebih banyak posisi mata dianggap tertutup.
EAR_LIMIT = 0.20
# Detik berturut-turut di bawah EAR_LIMIT. Naikkan untuk mengabaikan penutupan yang lebih lama.
EYE_SECONDS = 1.5
# Rasio tanpa satuan. Nilai lebih tinggi membutuhkan bukaan mulut lebih lebar.
MAR_LIMIT = 0.60
# Detik berturut-turut di atas MAR_LIMIT. Naikkan untuk mengabaikan bukaan mulut yang singkat.
MOUTH_SECONDS = 1.0
# Detik tanpa frame sebelum sinyal dianggap putus. Jeda lebih lama memulai sesi baru.
FRAME_TIMEOUT = 3.0

DEFAULTS = dict(nama_pekerja="Pekerja", tampil_titik=True, alarm_enabled=True,
                alarm_sound="beep", alarm_freq=1200, alarm_volume=70,
                alarm_interval_ms=1200, alarm_file="")
ALARM_KEYS = [k for k in DEFAULTS if k.startswith("alarm_")]
_limits = {"alarm_freq": (400, 2000), "alarm_volume": (0, 100), "alarm_interval_ms": (500, 3000)}
_lock = RLock()


def clean(values):
    result = {}
    if not isinstance(values, dict):
        return result
    for key, value in values.items():
        if key not in DEFAULTS:
            continue
        if key in _limits:
            low, high = _limits[key]
            try:
                value = max(low, min(high, int(value)))
            except (TypeError, ValueError, OverflowError):
                continue
        elif isinstance(DEFAULTS[key], bool):
            if not isinstance(value, bool):
                continue
        elif not isinstance(value, str):
            continue
        elif key == "alarm_sound" and value not in ("beep", "sirine", "pulse", "custom"):
            continue
        elif key == "alarm_file" and value not in ("", "alarm.mp3", "alarm.ogg", "alarm.wav"):
            continue
        elif key == "nama_pekerja":
            value = value.strip()[:80] or DEFAULTS[key]
        result[key] = value
    return result


def load(path):
    with _lock:
        try:
            values = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            values = {}
        return DEFAULTS | clean(values)


def save(path, values):
    with _lock:
        settings = load(path) | clean(values)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(settings, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, path)
        return settings
