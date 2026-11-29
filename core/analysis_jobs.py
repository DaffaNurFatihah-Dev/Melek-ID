"""Jalankan permintaan Gemini di latar belakang dan simpan hasilnya sementara."""
import logging
from threading import Lock, Thread
from time import monotonic

from . import gemini

logger = logging.getLogger(__name__)
RESULT_TTL = 3600
MAX_JOBS = 64
MAX_PENDING = 4


class AIJobs:
    def __init__(self):
        self.jobs = {}
        self.lock = Lock()

    def _expire_results(self):
        expired = monotonic() - RESULT_TTL
        for job_id, (finished, _) in list(self.jobs.items()):
            if finished is not None and finished < expired:
                del self.jobs[job_id]

    def get(self, job_id):
        with self.lock:
            self._expire_results()
            job = self.jobs.get(job_id)
            if job is None:
                return None
            finished, result = job
            return {"pending": True} if finished is None else {"pending": False, **result}

    def start(self, job_id, messages, report):
        with self.lock:
            self._expire_results()
            if job_id in self.jobs:
                return True
            if sum(finished is None for finished, _ in self.jobs.values()) >= MAX_PENDING:
                return False
            if len(self.jobs) >= MAX_JOBS:
                oldest = min((done, key) for key, (done, _) in self.jobs.items() if done is not None)
                del self.jobs[oldest[1]]
            self.jobs[job_id] = (None, None)
            Thread(target=self._answer, args=(job_id, messages, report), daemon=True).start()
            return True

    def _answer(self, job_id, messages, report):
        try:
            result = gemini.ask(messages, report)
        except Exception:
            logger.exception("Gagal memproses permintaan Analisis AI")
            result = {"ok": False, "text": "Jawaban belum dapat dimuat. Coba lagi."}
        with self.lock:
            self.jobs[job_id] = monotonic(), result
