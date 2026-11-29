"""Aturan deteksi dan pencatatan sesi dari sampel EAR/MAR per frame."""
import math
from dataclasses import dataclass

from . import config


@dataclass
class Episode:
    """Pengamatan berurutan yang memenuhi ambang untuk mata atau mulut."""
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
    """Tentukan status dan simpan episode. Sampel bisa berasal dari kamera atau tes."""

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

        has_face = all(value is not None and math.isfinite(value) for value in (eye, mouth))
        conditions = (
            (self.eye, eye, has_face and eye < config.EAR_LIMIT),
            (self.mouth, mouth, has_face and mouth > config.MAR_LIMIT),
        )
        changed = False
        for episode, value, matches in conditions:
            if matches:
                was_confirmed = episode.confirmed
                episode.observe(now, value)
                if was_confirmed != episode.confirmed:
                    changed = True
            elif episode.confirmed:
                changed = True

        # Simpan episode terkonfirmasi sebelum mereset kondisi yang sudah berakhir.
        if changed or now - self.saved >= 1:
            self.flush()
        for episode, _, matches in conditions:
            if not matches:
                episode.reset()

        if not has_face:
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
        return dict(
            status=status, ear=eye if has_face else None, mar=mouth if has_face else None,
            eye_seconds=self.eye.duration, mouth_seconds=self.mouth.duration,
            session=self.session, durasi=now - self.started,
        )

    def flush(self, finish=False):
        events = [episode for episode in (self.eye, self.mouth) if episode.confirmed]
        self.store.checkpoint(self.session, self.last, events, finish=finish)
        self.saved = self.last

    def close(self):
        if self.session is not None:
            self.flush(finish=True)
        self.session = None
        self.eye.reset()
        self.mouth.reset()
