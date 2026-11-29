"""Webcam -> Face Landmarker satu wajah -> episode -> snapshot dan SQLite."""
import math
import threading
import time
from dataclasses import dataclass

from . import config

MATA_KANAN = (33, 160, 158, 133, 153, 144)
MATA_KIRI = (362, 385, 387, 263, 373, 380)
MULUT = (78, 308, 13, 14)


def ear(points):
    width = math.dist(points[0], points[3])
    if width <= 0:
        return None
    return (math.dist(points[1], points[5]) + math.dist(points[2], points[4])) / (2 * width)


@dataclass
class Episode:
    kind: str
    minimum: float
    note: str
    start: float | None = None
    duration: float = 0
    extreme: float | None = None

    @property
    def confirmed(self):
        return self.start is not None and self.duration >= self.minimum

    def observe(self, now, value):
        if self.start is None:
            self.start = now
            self.extreme = value
        combine = min if self.kind == "NGANTUK" else max
        self.extreme = combine(self.extreme, value)
        self.duration = now - self.start

    def reset(self):
        self.start, self.duration, self.extreme = None, 0, None


class Tracking:
    """Menerima satu pengamatan per frame. Bisa diuji tanpa membuka webcam."""
    def __init__(self, store):
        self.store = store
        self.eye = Episode("NGANTUK", config.EYE_SECONDS, f"EAR < {config.EAR_LIMIT:.2f}")
        self.mouth = Episode("MENGUAP", config.MOUTH_SECONDS, f"MAR > {config.MAR_LIMIT:.2f}")
        self.session = None
        self.last = self.started = self.saved = 0

    def observe(self, now, eye, mouth):
        if self.session is not None and now - self.last > config.FRAME_TIMEOUT:
            self.close()
        if self.session is None:
            self.session = self.store.start(now)
            self.started = self.saved = now
        self.last = now
        face = all(x is not None and math.isfinite(x) for x in (eye, mouth))
        conditions = ((self.eye, eye, face and eye < config.EAR_LIMIT),
                      (self.mouth, mouth, face and mouth > config.MAR_LIMIT))
        changed = False
        for episode, value, matches in conditions:
            if matches:
                was = episode.confirmed
                episode.observe(now, value)
                changed |= was != episode.confirmed
            elif episode.confirmed:
                changed = True
        if changed or now - self.saved >= 1:
            self.flush()
        for episode, _, matches in conditions:
            if not matches:
                episode.reset()
        if not face:
            status = "TIDAK_ADA_WAJAH"
        elif self.eye.confirmed:
            status = "NGANTUK"
        elif self.mouth.confirmed:
            status = "MENGUAP"
        elif self.eye.start is not None:
            status = "MENUTUP"
        elif self.mouth.start is not None:
            status = "MEMBUKA"
        else:
            status = "NORMAL"
        return dict(status=status, ear=eye if face else None, mar=mouth if face else None,
                    eye_seconds=self.eye.duration, mouth_seconds=self.mouth.duration,
                    session=self.session, durasi=now-self.started)

    def flush(self, finish=False):
        events = [e for e in (self.eye, self.mouth) if e.confirmed]
        self.store.checkpoint(self.session, self.last, events, finish=finish)
        self.saved = self.last

    def close(self):
        if self.session is not None:
            self.flush(finish=True)
        self.session = None
        self.eye.reset()
        self.mouth.reset()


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
    h, w = frame.shape[:2]
    def points(indices):
        return [(landmarks[i].x * w, landmarks[i].y * h) for i in indices]
    right, left, mouth = (points(indices) for indices in (MATA_KANAN, MATA_KIRI, MULUT))
    a, b = ear(right), ear(left)
    width = math.dist(mouth[0], mouth[1])
    if a is None or b is None or not width:
        return None, None
    if draw:
        for x, y in right + left + mouth:
            cv2.circle(frame, (int(x), int(y)), 2, (6, 248, 198), -1)
    return (a+b)/2, math.dist(mouth[2], mouth[3])/width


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
                origin, wall, last_ms = time.monotonic(), time.time(), -1
                while not self.stopping.is_set():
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
            error = "Pemantauan terhenti. Periksa kamera, model wajah, dan akses ke folder data."
        finally:
            if cap is not None:
                cap.release()
            with self.lock:
                self.tracking.close()
                self.state, self.jpeg = idle(error="" if self.stopping.is_set() else error), None
