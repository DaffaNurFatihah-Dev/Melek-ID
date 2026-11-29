"""Jalur HTTP dan perakitan layanan Melek id. Jalankan dengan python app.py."""
import atexit
import os
import re
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile

from dotenv import load_dotenv
from flask import Flask, Response, jsonify, render_template, request, send_file, send_from_directory

from core import config, gemini, report_pdf, reports
from core.analysis_jobs import AIJobs
from core.database import Store, WIB
from core.detector import Detector


def create_app(data_dir=None, upload_dir=None):
    """Gunakan folder data lokal, atau folder terpisah untuk tes dan demo."""
    load_dotenv(config.ROOT / ".env")
    app = Flask(__name__)
    data = Path(data_dir or config.DATA)
    store = Store(data / "melek.db")
    settings_path = data / "settings.json"
    cfg = config.load(settings_path)
    detector = Detector(cfg, store)
    ai_jobs = AIJobs()
    atexit.register(detector.stop)
    uploads = Path(upload_dir or config.ROOT / "static" / "uploads")
    app.extensions.update(melek_store=store, melek_detector=detector)
    app.jinja_env.globals.update(kinds=reports.KINDS, periods=reports.PERIODS, intervals=reports.INTERVALS,
                                 sections=reports.SECTIONS, columns=reports.COLUMNS, sizes=reports.SIZES,
                                 duration=reports.duration, cell=reports.cell)

    def report_filters(default="today"):
        return {k: request.args.get(k, v) for k, v in
                dict(period=default, interval="auto", tipe="", start="", end="").items()}

    def build_report(filters, *, include_rows=False, **kwargs):
        active_session = detector.snapshot()["session"]
        return reports.report(store, filters, active_session, include_rows=include_rows, **kwargs)

    def int_arg(key, default):
        try:
            return int(request.args.get(key, default))
        except ValueError:
            raise reports.FilterError("Nomor halaman atau jumlah baris tidak valid.") from None

    def monitoring_page(view):
        f = report_filters("7d" if view == "riwayat" else "today")
        size = 10
        try:
            size = int_arg("size", 10)
            result = build_report(f, include_rows=True, page=int_arg("page", 1), size=size)
            error = ""
        except reports.FilterError as exc:
            result, error = None, str(exc)
            if size not in reports.SIZES:
                size = 10
        return render_template(f"{view}.html", view=view, nama=cfg["nama_pekerja"],
                               f=f, r=result, size=size, error=error)

    # Halaman utama
    @app.get("/")
    def dashboard():
        return monitoring_page("dashboard")

    @app.get("/analisis")
    def analisis():
        f = report_filters()
        end = datetime.now(WIB).replace(second=0, microsecond=0, tzinfo=None) + timedelta(minutes=1)
        f["period"] = "custom"
        f["start"] = f["start"] or (end - timedelta(days=1)).isoformat(timespec="minutes")
        f["end"] = f["end"] or end.isoformat(timespec="minutes")
        try:
            result, error = build_report(f), ""
        except reports.FilterError as exc:
            result, error = None, str(exc)
        return render_template("analisis.html", f=f, r=result, error=error)

    @app.get("/riwayat")
    def riwayat():
        return monitoring_page("riwayat")

    @app.get("/pengaturan")
    def pengaturan():
        return render_template("pengaturan.html", cfg=cfg)

    # Kendali webcam dan status alarm
    @app.get("/video_feed")
    def video_feed():
        return Response(detector.frames(), mimetype="multipart/x-mixed-replace; boundary=frame",
                        headers={"Cache-Control": "no-store"})

    @app.get("/api/status")
    def status():
        return jsonify(detector.snapshot() | {"alarm": {k: cfg[k] for k in config.ALARM_KEYS}})

    @app.post("/api/start")
    def start():
        if detector.start():
            return jsonify(ok=True)
        return jsonify(error="Webcam masih menutup sesi sebelumnya. Coba lagi sebentar."), 409

    @app.post("/api/stop")
    def stop():
        detector.stop()
        return jsonify(ok=True)

    # Tren, riwayat, dan ekspor
    @app.get("/api/stats")
    def stats():
        view = request.args.get("view", "dashboard")
        if view not in ("dashboard", "riwayat"):
            raise reports.FilterError("Halaman tidak dikenal.")
        f = report_filters("7d" if view == "riwayat" else "today")
        table = request.args.get("table") == "1"
        try:
            r = build_report(f, include_rows=table, page=int_arg("page", 1) if table else 1,
                             size=int_arg("size", 10) if table else 10)
            error = ""
        except reports.FilterError as exc:
            if table:
                raise
            r, error = None, str(exc)
        payload = dict(trend=render_template("_trend.html", r=r, error=error, f=f),
                       total=r["total"] if r else None, start=r["start"] if r and r["total"] else "")
        if table:
            payload.update(table=render_template("_event_table.html", r=r, f=f, view=view, size=r["size"]),
                           page=r["page"])
        if view == "dashboard":
            payload["cards"] = render_template("_counts.html", today=build_report({"period": "today"}),
                                               active=build_report({"period": "active"}))
        return jsonify(payload)

    @app.route("/api/events", methods=["GET", "DELETE"])
    def events():
        if request.method == "DELETE":
            with detector.lock:
                if detector.snapshot()["running"]:
                    return jsonify(error="Hentikan sesi sebelum menghapus riwayat kejadian."), 409
                store.clear_events()
            return jsonify(ok=True)
        return jsonify(build_report(report_filters("7d"), page=int_arg("page", 1),
                                    size=int_arg("size", 10), include_rows=True))

    @app.errorhandler(reports.FilterError)
    def bad_filter(error):
        return jsonify(error=str(error)), 400

    @app.get("/api/report-preview")
    def preview():
        selected, _ = reports.selection(request.args)
        r = build_report(report_filters("7d"))
        return jsonify(label=r["label"], kind=reports.KINDS.get(r["tipe"], "Semua"), total=r["total"],
                       sections=[reports.SECTIONS[s] for s in selected], interval=reports.INTERVALS[r["interval"]])

    @app.get("/laporan.pdf")
    def download():
        selected, columns = reports.selection(request.args)
        r = build_report(report_filters("7d"), all_rows=True, include_rows="table" in selected)
        dates = [datetime.fromisoformat(r[key]).strftime("%Y%m%d-%H%M%S") for key in ("start", "end")]
        return send_file(report_pdf.build(r, selected, columns), mimetype="application/pdf", as_attachment=True,
                         download_name="Melek-id_"+"_".join(dates)+"_WIB.pdf")

    # Preferensi pengguna dan suara alarm
    @app.route("/api/settings", methods=["GET", "POST"])
    def settings():
        if request.method == "POST":
            values = request.get_json()
            if not isinstance(values, dict):
                return jsonify(error="Pengaturan tidak valid."), 400
            with detector.lock:
                cfg.update(config.save(settings_path, {k:v for k,v in values.items() if k != "alarm_file"}))
        return jsonify(cfg)

    @app.post("/api/alarm/upload")
    def upload_alarm():
        f = request.files.get("file")
        ext = Path(f.filename or "").suffix.lower() if f else ""
        if ext not in (".mp3", ".wav", ".ogg"):
            return jsonify(error="Pakai file MP3, WAV, atau OGG."), 400
        uploads.mkdir(parents=True, exist_ok=True)
        name = "alarm" + ext
        with NamedTemporaryFile(dir=uploads, delete=False) as tmp:
            path = Path(tmp.name)
        try:
            f.save(path)
            with detector.lock:
                os.replace(path, uploads / name)
                cfg.update(config.save(settings_path, {"alarm_file": name, "alarm_sound": "custom"}))
        finally:
            path.unlink(missing_ok=True)
        return jsonify(ok=True, file=name)

    @app.get("/alarm/<name>")
    def alarm_file(name):
        return send_from_directory(uploads, name, max_age=0)

    # Ringkasan dan percakapan Gemini
    def answer_ai(messages, payload):
        job_id = payload.get("job_id") if isinstance(payload, dict) else None
        if job_id is None:
            return jsonify(gemini.ask(messages, build_report(report_filters())))
        if not isinstance(job_id, str) or not re.fullmatch(r"[0-9a-f]{32}", job_id):
            return jsonify(error="ID permintaan AI tidak valid."), 400
        existing = ai_jobs.get(job_id)
        if existing is not None:
            return jsonify(existing)
        if not ai_jobs.start(job_id, messages, build_report(report_filters())):
            return jsonify(error="Analisis AI sedang sibuk. Coba lagi sebentar."), 429
        return jsonify(pending=True), 202

    @app.post("/api/ai/insight")
    def ai_insight():
        return answer_ai([{"role": "user", "text": gemini.INSIGHT_PROMPT}], request.get_json(silent=True))

    @app.post("/api/ai/chat")
    def ai_chat():
        payload = request.get_json(silent=True)
        messages = payload.get("messages") if isinstance(payload, dict) else None
        if not isinstance(messages, list) or not messages or not all(
                isinstance(m, dict) and m.get("role") in ("user", "model")
                and isinstance(m.get("text"), str) and m["text"].strip() for m in messages):
            return jsonify(error="Tulis pertanyaan terlebih dahulu."), 400
        return answer_ai(messages, payload)

    @app.get("/api/ai/jobs/<job_id>")
    def ai_job(job_id):
        result = ai_jobs.get(job_id)
        if result is None:
            return jsonify(error="Permintaan AI sudah tidak tersedia. Kirim ulang untuk mencoba lagi."), 404
        return jsonify(result)

    @app.context_processor
    def defaults():
        now = datetime.now(WIB)
        return {"wib_day": now.strftime("%Y-%m-%dT00:00"), "wib_now": now.strftime("%Y-%m-%dT%H:%M")}

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=5000, threaded=True, debug=False)
