"""Baca webcam, ukur rasio landmark, dan siapkan video serta status untuk Flask."""
import logging
import math
import threading
import time

from . import config
from .tracking import Tracking

logger = logging.getLogger(__name__)

MATA_KANAN = (33, 160, 158, 133, 153, 144)
MATA_KIRI = (362, 385, 387, 263, 373, 380)
MULUT = (78, 308, 13, 14)
CAMERA_WIDTH, CAMERA_HEIGHT = 1280, 720


def ear(points):
    """Rata-rata dua jarak vertikal kelopak dibagi lebar mata."""
    width = math.dist(points[0], points[3])
    if width <= 0:
        return None
    first_gap = math.dist(points[1], points[5])
    second_gap = math.dist(points[2], points[4])
    return (first_gap + second_gap) / (2 * width)


def open_model():
    import mediapipe as mp
    vision = mp.tasks.vision
    if not config.MODEL.is_file():
        raise FileNotFoundError("Model wajah belum tersedia. Ikuti langkah unduh model di README.")
    opts = vision.FaceLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_buffer=config.MODEL.read_bytes()),
        running_mode=vision.RunningMode.VIDEO, num_faces=1)
    return vision.FaceLandmarker.create_from_options(opts)


def measure(frame, landmarks, draw):
    import cv2
    height, width = frame.shape[:2]

    # Koordinat x dan y dari MediaPipe masing-masing dinormalisasi terhadap lebar dan tinggi.
    def points(indices):
        return [(landmarks[i].x * width, landmarks[i].y * height) for i in indices]

    right_eye = points(MATA_KANAN)
    left_eye = points(MATA_KIRI)
    mouth = points(MULUT)
    right_ear, left_ear = ear(right_eye), ear(left_eye)
    mouth_width = math.dist(mouth[0], mouth[1])
    if right_ear is None or left_ear is None or not mouth_width:
        return None, None
    if draw:
        for x, y in right_eye + left_eye + mouth:
            cv2.circle(frame, (int(x), int(y)), 2, (6, 248, 198), -1)
    mean_ear = (right_ear + left_ear) / 2
    mar = math.dist(mouth[2], mouth[3]) / mouth_width
    return mean_ear, mar


def idle(status="NONAKTIF", error=""):
    return dict(running=False, status=status, error=error, session=None, durasi=0,
                ear=None, mar=None, eye_seconds=0, mouth_seconds=0)


class Detector:
    def __init__(self, cfg, store):
        self.cfg = cfg
        self.tracking = Tracking(store)
        self.lock = threading.RLock()
        self.thread = None
        self.stopping = threading.Event()
        self.state = idle()
        self.jpeg = None
        self.last_frame = 0

    def start(self):
        with self.lock:
            if self.thread and self.thread.is_alive():
                return self.state["running"] and not self.stopping.is_set()
            self.stopping.clear()
            self.state = idle("MEMULAI") | {"running": True}
            self.thread = threading.Thread(target=self._loop, daemon=True)
            self.thread.start()
            return True

    def stop(self):
        with self.lock:
            self.stopping.set()
            self.tracking.close()
            self.state, self.jpeg = idle(), None
            thread = self.thread
        if thread:
            thread.join(timeout=1)

    def snapshot(self):
        with self.lock:
            if self.state["session"] and time.monotonic() - self.last_frame > config.FRAME_TIMEOUT:
                self.tracking.close()
                self.jpeg = None
                self.state = idle("MENUNGGU_FRAME") | {"running": True}
            return self.state.copy()

    def frames(self):
        previous = None
        while self.snapshot()["running"]:
            with self.lock:
                jpeg = self.jpeg
            if jpeg is not None and previous is not jpeg:
                previous = jpeg
                yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpeg + b"\r\n"
            time.sleep(0.035)

    def _loop(self):
        cap = None
        error = ""
        try:
            import cv2
            import mediapipe as mp
            with open_model() as model:
                if self.stopping.is_set():
                    return
                cap = cv2.VideoCapture(0)
                if not cap.isOpened():
                    raise RuntimeError("Webcam default tidak bisa dibuka. Periksa izin kamera dan tutup aplikasi lain yang memakainya.")
                cap.set(cv2.CAP_PROP_FRAME_WIDTH, CAMERA_WIDTH)
                cap.set(cv2.CAP_PROP_FRAME_HEIGHT, CAMERA_HEIGHT)
                origin, wall, last_ms = time.monotonic(), time.time(), -1
                while not self.stopping.is_set():
                    ok, frame = cap.read()
                    # Jika mode 16:9 membuat pembacaan awal gagal, buka ulang dengan mode bawaan.
                    if not ok and last_ms == -1 and cap.open(0):
                        ok, frame = cap.read()
                    if not ok:
                        raise RuntimeError("Webcam berhenti mengirim gambar. Periksa koneksi kamera, lalu mulai lagi.")
                    clock = time.monotonic()
                    epoch = wall + (clock-origin)
                    last_ms = max(last_ms+1, int((clock-origin)*1000))
                    frame = cv2.flip(frame, 1)
                    rgb = mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
                    faces = model.detect_for_video(rgb, last_ms).face_landmarks
                    eye, mouth = measure(frame, faces[0], self.cfg["tampil_titik"]) if faces else (None, None)
                    encoded, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 75])
                    with self.lock:
                        if self.stopping.is_set():
                            break
                        result = self.tracking.observe(epoch, eye, mouth)
                        self.last_frame = clock
                        self.state.update(result)
                        if encoded:
                            self.jpeg = buf.tobytes()
        except ImportError:
            error = "Dependensi deteksi belum siap. Pasang requirements.txt sesuai README."
        except (FileNotFoundError, RuntimeError) as exc:
            error = str(exc)
        except Exception:
            logger.exception("Gagal memproses frame webcam")
            error = "Pemantauan terhenti. Periksa kamera, model wajah, dan akses ke folder data."
        finally:
            if cap is not None:
                cap.release()
            with self.lock:
                self.tracking.close()
                self.state, self.jpeg = idle(error="" if self.stopping.is_set() else error), None
