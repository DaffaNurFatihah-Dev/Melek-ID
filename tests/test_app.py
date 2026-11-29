"""Regresi Melek id. Seluruh tes memakai direktori sementara dan frame simulasi."""
import io
import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing, nullcontext
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock, patch

import requests
from pypdf import PdfReader
from werkzeug.datastructures import MultiDict

from app import create_app
from core import config, reports
from core.database import Store, WIB, stamp
from core.tracking import Tracking


class LocalApp(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.app = create_app(self.path, self.path / "uploads")
        self.app.testing = True
        self.client = self.app.test_client()
        self.db = self.app.extensions["melek_store"]
        self.start = datetime(2026, 5, 12, 13, tzinfo=WIB).timestamp()
        self.filters = {"period":"custom", "start":"2026-05-12T13:00", "end":"2026-05-12T14:00"}

    def seed(self):
        sid = self.db.start(self.start)
        self.db.checkpoint(sid, self.start + 2500, [], finish=True)
        with self.db.connection() as db:
            db.executemany("INSERT INTO events(ts,tipe,session_id,duration,value,detail) VALUES(?,?,?,?,?,?)",
                           [(stamp(self.start+i), "NGANTUK" if i%2==0 else "MENGUAP", sid,
                             1.6, .12 if i%2==0 else .7, f"catatan-{i:03d}") for i in range(137)])

    def get_pdf(self, sections, columns=(), **params):
        q = MultiDict(self.filters | params)
        q.setlist("section", sections)
        q.setlist("column", columns)
        response = self.client.get("/laporan.pdf", query_string=q)
        self.assertEqual(response.status_code, 200, response.get_data()[:100])
        self.assertIn("WIB.pdf", response.headers["Content-Disposition"])
        reader = PdfReader(io.BytesIO(response.data))
        return [p.extract_text() for p in reader.pages]

    def test_short_eye_and_one_sustained_episode(self):
        t = Tracking(self.db)
        for offset, eye in [(0,.19),(.8,.19),(1,.2),(2,.18),(3,.12),(3.5,.16),(5,.13),(6,.3)]:
            state = t.observe(self.start+offset, eye, .60)
            if offset == .8:
                self.assertEqual(state["status"], "MENUTUP")
            if offset == 3.5:
                self.assertEqual(state["status"], "NGANTUK")
        t.close()
        r = reports.report(self.db,self.filters)
        self.assertEqual(r["total"], 1)
        self.assertEqual((r["rows"][0]["duration"], r["rows"][0]["value"]), (3, .12))
        self.assertEqual(r["rows"][0]["ts"], stamp(self.start+2))

    def test_face_loss_resets_both_and_uses_last_matching_sample(self):
        t = Tracking(self.db)
        for offset in (0,.8):
            t.observe(self.start+offset,.1,.8)
        t.observe(self.start+1,None,None)
        t.observe(self.start+2,.1,.7)
        t.observe(self.start+2.5,.1,.7)
        self.assertEqual(reports.report(self.db,self.filters)["total"],0)
        t.observe(self.start+3.5,.1,.9)
        t.observe(self.start+4,None,None)
        t.close()
        rows = reports.report(self.db,self.filters)["rows"]
        self.assertEqual(len(rows),2)
        self.assertTrue(all(r["duration"]==1.5 for r in rows))
        self.assertEqual(next(r for r in rows if r["tipe"]=="MENGUAP")["value"], .9)

    def test_stop_disconnect_and_two_sessions_exclude_pause(self):
        t = Tracking(self.db)
        for offset in (0,1,2):
            t.observe(self.start+offset,.15,.2)
        # A stalled camera that delivers another frame is a new session.
        t.observe(self.start+100,.15,.2)
        t.observe(self.start+101,.15,.2)
        t.close()
        summary = reports.report(self.db,self.filters)
        self.assertEqual(summary["seconds"],3)
        self.assertEqual(summary["total"],1)
        self.assertEqual(summary["rows"][0]["duration"],2)
        with self.db.connection() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM sessions WHERE ended=last_seen").fetchone()[0],2)

    def test_webcam_disconnect_finalizes_last_valid_measurement(self):
        import cv2
        import numpy as np
        from types import SimpleNamespace
        from core.detector import MATA_KANAN, MATA_KIRI, MULUT

        # Rasio mata 0,1 dan mulut 0,2 pada wajah sintetis.
        points = [SimpleNamespace(x=0., y=0.) for _ in range(478)]
        for ids in (MATA_KANAN, MATA_KIRI):
            for idx, (x,y) in zip(ids, [(0,.5),(.2,.45),(.7,.45),(1,.5),(.7,.55),(.2,.55)]):
                points[idx] = SimpleNamespace(x=x,y=y)
        for idx, (x,y) in zip(MULUT, [(0,.5),(1,.5),(.5,.4),(.5,.6)]):
            points[idx] = SimpleNamespace(x=x,y=y)
        model = Mock()
        model.detect_for_video.return_value.face_landmarks = [points]
        cap = Mock()
        frame = np.zeros((100,100,3),dtype=np.uint8)
        cap.read.side_effect = [(True,frame)]*4 + [(False,None)]
        detector = self.app.extensions["melek_detector"]
        with patch("core.detector.open_model",return_value=nullcontext(model)), \
             patch("cv2.VideoCapture",return_value=cap) as capture, patch("core.detector.time") as clock:
            clock.monotonic.side_effect = [0,0,1,1.5,2]
            clock.time.return_value = self.start
            detector._loop()
        capture.assert_called_once_with(0)
        cap.set.assert_any_call(cv2.CAP_PROP_FRAME_WIDTH, 1280)
        cap.set.assert_any_call(cv2.CAP_PROP_FRAME_HEIGHT, 720)
        cap.open.assert_not_called()
        cap.release.assert_called_once()
        self.assertFalse(detector.snapshot()["running"])
        self.assertIn("berhenti",detector.snapshot()["error"])
        r = reports.report(self.db,self.filters)
        self.assertEqual((r["total"],r["seconds"],r["rows"][0]["duration"]),(1,2,2))
        self.assertAlmostEqual(r["rows"][0]["value"],.1)

    def test_webcam_recovers_when_widescreen_cannot_stream(self):
        import numpy as np

        model = Mock()
        model.detect_for_video.return_value.face_landmarks = []
        cap = Mock()
        frame = np.zeros((48, 64, 3), dtype=np.uint8)
        cap.read.side_effect = [(False, None), (True, frame), (False, None)]
        detector = self.app.extensions["melek_detector"]
        with patch("core.detector.open_model", return_value=nullcontext(model)), \
             patch("cv2.VideoCapture", return_value=cap):
            detector._loop()
        cap.open.assert_called_once_with(0)
        cap.release.assert_called_once()
        model.detect_for_video.assert_called_once()

    def test_crash_recovery_and_active_filter(self):
        t = Tracking(self.db)
        for offset in (0,1,2):
            t.observe(self.start+offset,.1,.1)
        r = reports.report(self.db,{"period":"active"},t.session)
        self.assertEqual((r["seconds"],r["total"]),(2,1))
        recovered = Store(self.db.path)
        with recovered.connection() as db:
            s = db.execute("SELECT * FROM sessions").fetchone()
            self.assertEqual(s["ended"],stamp(self.start+2))
        self.assertFalse(reports.report(recovered,{"period":"active"},t.session)["monitored"])
        self.assertEqual(reports.report(recovered,self.filters)["seconds"],2)

    def test_migration_legacy_nulls(self):
        path = self.path / "lama.db"
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("CREATE TABLE events(id INTEGER PRIMARY KEY, ts TEXT, tipe TEXT,detail TEXT)")
            db.execute("INSERT INTO events VALUES (1,?,?,?)",(stamp(self.start),"NGANTUK","Catatan asli"))
        Store(path)
        r = reports.report(Store(path),self.filters)
        self.assertEqual(r["legacy"],1)
        self.assertFalse(r["monitored"])
        row = r["rows"][0]
        for key in ("duration","session_id","value"):
            self.assertEqual(reports.cell(row,key),"—")
        self.assertEqual(row["detail"],"Catatan asli")

    def test_filter_pagination_totals_and_boundaries(self):
        self.seed()
        for kind, expected in [("",137),("MENGUAP",68),("NGANTUK",69)]:
            f = self.filters | {"tipe":kind}
            for interval in ("auto","minute","hour","day"):
                d = self.client.get("/api/events",query_string=f | {"interval":interval,"page":99}).json
                self.assertEqual(d["total"],expected)
                self.assertEqual(sum(b["total"] for b in d["bins"]),expected)
                self.assertEqual(sum(d["totals"].values()),expected)
                self.assertEqual(d["seconds"],2500)
            if not kind:
                self.assertEqual((d["page"],len(d["rows"]),d["first"],d["last"]),(14,7,131,137))
                self.assertEqual(d["rows"][-1]["detail"],"catatan-000")
        d = reports.report(self.db,self.filters | {"start":"2026-05-12T13:01","end":"2026-05-12T13:02"})
        self.assertEqual((d["total"],d["seconds"]),(60,60))
        for size in (10,25,50,100):
            self.assertEqual(len(self.client.get("/api/events",query_string=self.filters|{"size":size}).json["rows"]),size)

    def test_pdf_all_results_filtered_and_repeat_headers(self):
        self.seed()
        pages = self.get_pdf(["table"],["ts","detail"],page="2",size="10")
        self.assertGreater(len(pages),1)
        for page_no,p in enumerate(pages,1):
            self.assertIn("Waktu mulai",p)
            self.assertIn("Detail",p)
            self.assertIn(f"Halaman {page_no}",p)
            for excluded in ("EAR / MAR","Durasi","Sesi"):
                self.assertNotIn(excluded,p)
        full = "\n".join(pages)
        filtered = "\n".join(self.get_pdf(["table"],["detail"],tipe="MENGUAP"))
        for i in range(137):
            marker = f"catatan-{i:03d}"
            self.assertEqual(full.count(marker),1)
            self.assertEqual(filtered.count(marker),i%2)
        self.assertNotIn("Waktu mulai",filtered)

    def test_full_a4_report_and_empty_page_selection(self):
        self.seed()
        params = MultiDict(self.filters)
        params.setlist("section", list(reports.SECTIONS))
        params.setlist("column", list(reports.COLUMNS))
        response = self.client.get("/laporan.pdf",query_string=params)
        self.assertEqual(response.status_code,200)
        reader = PdfReader(io.BytesIO(response.data))
        for page in reader.pages:
            self.assertAlmostEqual(float(page.mediabox.width),595.28,places=1)
            self.assertAlmostEqual(float(page.mediabox.height),841.89,places=1)
        text = "\n".join(page.extract_text() for page in reader.pages)
        for label in reports.COLUMNS.values():
            self.assertIn(label,text)
        self.assertIn("EAR 0,120",text)
        self.assertIn("MAR 0,700",text)
        self.assertEqual(text.count("catatan-"),137)
        self.assertIn("41 mnt 40 dtk",text)

    def test_stop_endpoint_closes_episode_at_last_frame(self):
        detector = self.app.extensions["melek_detector"]
        for offset in (0,1,2,2.25):
            detector.tracking.observe(self.start+offset,.1,.2)
        self.assertEqual(self.client.post("/api/stop").status_code,200)
        status = self.client.get("/api/status").json
        self.assertFalse(status["running"])
        self.assertEqual(status["status"],"NONAKTIF")
        with self.db.connection() as db:
            self.assertEqual(db.execute("SELECT ended FROM sessions").fetchone()[0],stamp(self.start+2.25))
        self.assertEqual(reports.report(self.db,self.filters)["rows"][0]["duration"],2.25)

    def test_chat_keeps_conversation_and_selected_period(self):
        self.seed()
        messages = [{"role":"user","text":"Berapa kejadian?"},{"role":"model","text":"68"},
                    {"role":"user","text":"Berapa lama dipantau?"}]
        with patch.dict(os.environ,{"GEMINI_API_KEY":"unit-test"}), patch("core.gemini.requests.post") as send:
            send.return_value.json.return_value = {"candidates":[{"content":{"parts":[{"text":"41 menit 40 detik."}]}}]}
            result = self.client.post("/api/ai/chat",query_string=self.filters|{"tipe":"MENGUAP"},
                                      json={"messages":messages}).json
            self.assertEqual(result,{"ok":True,"text":"41 menit 40 detik."})
            body = send.call_args.kwargs["json"]
            self.assertEqual([part["role"] for part in body["contents"]],["user","model","user"])
            self.assertIn('"MENGUAP": 68',body["systemInstruction"]["parts"][0]["text"])

    def test_chart_only_and_export_validation(self):
        self.seed()
        text = "\n".join(self.get_pdf(["chart"]))
        self.assertIn("Grafik tren",text)
        self.assertNotIn("Tabel detail",text)
        self.assertNotIn("catatan-",text)
        self.assertNotIn("Ringkasan statistik",text)
        for params in ({},{"section":"table"},{"section":"table","column":"x"}):
            for url in ("/api/report-preview","/laporan.pdf"):
                self.assertEqual(self.client.get(url,query_string=self.filters|params).status_code,400)
        r = self.client.get("/api/report-preview",query_string=self.filters|{"section":"chart","tipe":"MENGUAP"}).json
        self.assertEqual((r["total"],r["sections"]),(68,["Grafik tren"]))

    def test_empty_unmonitored_monitored_and_invalid(self):
        self.assertIn("Belum ada",reports.report(self.db,self.filters)["state"])
        t = Tracking(self.db)
        t.observe(self.start,.3,.3)
        t.observe(self.start+2,.3,.3)
        t.close()
        r = reports.report(self.db,self.filters)
        self.assertIn("Dipantau tanpa",r["state"])
        self.assertIn("0 kejadian","\n".join(self.get_pdf(["summary","table"],["ts"])))
        for query in ({"period":"custom"},{"size":999},{"period":"30d","interval":"minute"},{"tipe":"x"}):
            self.assertEqual(self.client.get("/api/events",query_string=query).status_code,400)
        self.seed()
        self.assertEqual(reports.report(self.db,self.filters)["state"],"137 kejadian")

    def test_preferences_ignore_old_thresholds_and_keep_custom_sound(self):
        path = self.path / "settings.json"
        path.write_text(json.dumps({"ear_default":.8,"kamera_index":5,"alarm_volume":35,"alarm_sound":"pulse"}))
        prefs = config.load(path)
        self.assertEqual(prefs["alarm_volume"],35)
        self.assertNotIn("ear_default",prefs)
        self.assertNotIn("kamera_index",prefs)
        self.client.post("/api/settings",json={"batas_mar":.1,"alarm_volume":40})
        self.assertNotIn("batas_mar",config.load(path))
        r = self.client.post("/api/alarm/upload",data={"file":(io.BytesIO(b"sample"),"sample.ogg")})
        self.assertEqual(r.json["file"],"alarm.ogg")
        self.assertEqual(self.client.get("/api/settings").json["alarm_sound"],"custom")
        with self.client.get("/alarm/alarm.ogg") as sound:
            self.assertEqual(sound.data,b"sample")

    def test_ai_offline_and_aggregate_payload(self):
        self.seed()
        with patch.dict(os.environ,{"GEMINI_API_KEY":""}):
            for page in ("/","/riwayat","/analisis","/pengaturan","/api/stats"):
                self.assertEqual(self.client.get(page).status_code,200)
            for route in ("/api/ai/insight","/api/ai/chat"):
                r = self.client.post(route,json={"messages":[{"role":"user","text":"Ringkas"}]})
                self.assertFalse(r.json["ok"])
            self.get_pdf(["summary"])
        with patch.dict(os.environ,{"GEMINI_API_KEY":"unit-test"}), patch("core.gemini.requests.post",side_effect=requests.Timeout) as send:
            r = self.client.post("/api/ai/insight",query_string=self.filters|{"tipe":"MENGUAP"})
            self.assertFalse(r.json["ok"])
            body = send.call_args.kwargs["json"]["systemInstruction"]["parts"][0]["text"]
            self.assertIn('"MENGUAP": 68',body)
            self.assertNotIn("catatan-",body)


if __name__ == "__main__":
    unittest.main()
