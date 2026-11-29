"""Jalankan Melek id dengan riwayat sintetis untuk demo grafik dan PDF."""
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from app import create_app
from core.database import WIB
from core.tracking import Tracking


def seed_demo(store):
    """Masukkan sampel rasio buatan lewat aturan deteksi yang sama dengan webcam."""
    now = datetime.now(WIB).replace(second=0, microsecond=0).timestamp()
    # Tiap pasangan berisi menit sebelum sekarang dan awal episode (dalam detik).
    sessions = (
        (40, {10: "NGANTUK", 50: "MENGUAP"}),
        (21, {15: "MENGUAP", 25: "NGANTUK", 48: "NGANTUK"}),
        (8, {8: "MENGUAP"}),
    )
    tracking = Tracking(store)
    for minutes_ago, episodes in sessions:
        start = now - minutes_ago * 60
        for second in range(61):
            # Tiap rasio abnormal bertahan selama tiga sampel, berjarak satu detik.
            kind = next((episodes[s] for s in range(second - 2, second + 1) if s in episodes), None)
            eye = 0.12 if kind == "NGANTUK" else 0.30
            mouth = 0.75 if kind == "MENGUAP" else 0.25
            tracking.observe(start + second, eye, mouth)
        tracking.close()


if __name__ == "__main__":
    with TemporaryDirectory(prefix="melek-id-demo-") as directory:
        data = Path(directory)
        app = create_app(data, data / "uploads")
        seed_demo(app.extensions["melek_store"])
        print("DATA SINTETIS. Buka http://127.0.0.1:5001/riwayat untuk demo grafik dan PDF.")
        try:
            app.run(host="127.0.0.1", port=5001, threaded=True)
        finally:
            app.extensions["melek_detector"].stop()
