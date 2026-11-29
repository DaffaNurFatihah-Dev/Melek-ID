"""Uji browser lokal secara headless. Jalankan dengan python -m tests.browser_check."""
import argparse
import logging
import tempfile
from datetime import datetime
from io import BytesIO
from pathlib import Path
from threading import Event, Thread
from unittest.mock import patch

from PIL import Image
from playwright.sync_api import expect, sync_playwright
from werkzeug.serving import make_server

from app import create_app
from core.database import WIB, stamp


def check_layout(page):
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), page.url
    links = page.locator("nav a").all()
    for left, right in zip(links, links[1:]):
        a, b = left.bounding_box(), right.bounding_box()
        assert b["x"] >= a["x"]+a["width"]-1 or b["y"] >= a["y"]+a["height"]-1
    assert page.locator("h1").is_visible()


def check_sidebar(page, url, mobile):
    sidebar = page.locator(".sidebar")
    expanded = sidebar.bounding_box()
    page.evaluate("window.scrollTo({top: 600, behavior: 'instant'})")
    assert page.evaluate("scrollY > 0")
    assert sidebar.bounding_box()["y"] <= expanded["y"] + 1

    page.get_by_role("button", name="Ciutkan sidebar").click()
    toggle = page.get_by_role("button", name="Lebarkan sidebar")
    expect(toggle).to_have_attribute("aria-expanded", "false")
    dimension = "height" if mobile else "width"
    page.wait_for_function("""([dimension, expanded]) =>
        document.querySelector('.sidebar').getBoundingClientRect()[dimension] < expanded - 8
    """, arg=[dimension, expanded[dimension]])
    page.get_by_role("link", name="Riwayat", exact=True).click()
    expect(toggle).to_be_visible()
    expect(page.get_by_role("link", name="Riwayat", exact=True)).to_have_attribute("aria-current", "page")
    check_layout(page)
    toggle.click()
    page.goto(url)
    expect(page.get_by_role("button", name="Ciutkan sidebar")).to_be_visible()


def check_camera_preview(page, url):
    status = {"running": False, "status": "NONAKTIF", "session": None, "durasi": 2,
              "ear": .28, "mar": .21, "error": "", "alarm": {"alarm_enabled": False}}
    frame = BytesIO()
    Image.new("RGB", (1280, 720), "#3c7566").save(frame, format="PNG")
    page.route("**/api/status", lambda route: route.fulfill(json=status))
    page.route("**/video_feed?*", lambda route: route.fulfill(content_type="image/png", body=frame.getvalue()))
    page.goto(url)
    for size in ({"width": 1366, "height": 768}, {"width": 390, "height": 844}):
        page.set_viewport_size(size)
        status.update(running=False, status="NONAKTIF", session=None)
        expect(page.locator("#video")).to_be_hidden()
        idle = page.locator("#camera-frame").bounding_box()
        status.update(running=True, status="NORMAL", session=1)
        expect(page.locator("#video")).to_be_visible()
        page.wait_for_function("""() => {
            const frame = document.querySelector('#video');
            return frame.naturalWidth === 1280 && frame.naturalHeight === 720;
        }""")
        video = page.locator("#video").bounding_box()
        stage = page.locator("#camera-frame").bounding_box()
        assert abs(stage["width"] / stage["height"] - 16 / 9) < .01, stage
        assert abs(stage["height"] - idle["height"]) < 1
        assert abs(video["width"] - stage["width"]) < 1
        assert abs(video["height"] - stage["height"]) < 1
        assert page.locator("#video").evaluate("element => getComputedStyle(element).objectFit") == "contain"
        check_layout(page)

    if page.evaluate("document.fullscreenEnabled"):
        page.get_by_role("button", name="Layar penuh", exact=True).click()
        page.wait_for_function("document.fullscreenElement?.id === 'camera-frame'")
        assert page.locator("#video").evaluate("element => getComputedStyle(element).objectFit") == "contain"
        page.get_by_role("button", name="Keluar dari layar penuh").click()
        page.wait_for_function("document.fullscreenElement === null")


def check_ai_navigation(page, url):
    release = Event()
    sent = []

    def answer(messages, report):
        sent.append(messages)
        if not release.wait(timeout=20):
            return {"ok": False, "text": "Tes menunggu terlalu lama"}
        return {"ok": True, "text": "Balasan sintetis untuk " + messages[-1]["text"]}

    with patch("core.gemini.ask", side_effect=answer):
        try:
            page.goto(url + "/analisis?period=7d")
            expect(page.locator("select[name=period]")).to_have_count(0)
            expect(page.locator("[name=start]")).to_be_visible()
            expect(page.locator("[name=end]")).to_be_visible()
            page.locator("[name=start]").fill("2026-05-12T13:00")
            page.locator("[name=end]").fill("2026-05-12T14:00")
            page.get_by_role("button", name="Terapkan filter").click()
            expect(page.locator("#insight")).to_have_attribute(
                "data-scope", "12/05/2026 13:00 – 14:00 WIB · Semua jenis kejadian",
            )
            with page.expect_response(lambda r: "/api/ai/insight?" in r.url and r.status == 202):
                page.locator("#insight").click()
            expect(page.locator("#answer")).to_have_text("Menganalisis…")
            page.locator("#msg").fill("Ada berapa kejadian?")
            with page.expect_response(lambda r: "/api/ai/chat?" in r.url and r.status == 202):
                page.get_by_role("button", name="Kirim", exact=True).click()
            expect(page.locator("#chat-progress")).to_be_visible()
            page.get_by_role("link", name="Dashboard").click()
            # Simulasikan navigasi setelah server menerima POST, sebelum browser menyimpan responsnya.
            page.evaluate("""() => {
              const key = 'melek.ai.chat.v1';
              const saved = JSON.parse(localStorage.getItem(key));
              saved.job.submitted = false;
              localStorage.setItem(key, JSON.stringify(saved));
            }""")
            with page.expect_response(lambda r: "/api/ai/chat?" in r.url and r.status == 200):
                page.get_by_role("link", name="Analisis AI").click()
            expect(page.locator("#answer")).to_have_text("Menganalisis…")
            expect(page.locator("#chat .me")).to_have_text("Ada berapa kejadian?")
            expect(page.locator("#chat-progress")).to_be_visible()

            page.get_by_role("link", name="Riwayat").click()
            release.set()
            page.get_by_role("link", name="Analisis AI").click()
            expect(page.locator("#answer")).to_contain_text("Balasan sintetis")
            expect(page.locator("#answer-scope")).to_contain_text("12/05/2026 13:00 – 14:00")
            expect(page.locator("#chat")).to_contain_text("Balasan sintetis untuk Ada berapa kejadian?")
            page.reload()
            expect(page.locator("#answer")).to_contain_text("Balasan sintetis")
            expect(page.locator("#chat .bubble")).to_have_count(2)
            assert len(sent) == 2

            page.locator("#msg").fill("Bagaimana durasinya?")
            page.get_by_role("button", name="Kirim", exact=True).click()
            expect(page.locator("#chat .bubble")).to_have_count(4)
            assert [item["role"] for item in sent[-1]] == ["user", "model", "user"]
            page.once("dialog", lambda dialog: dialog.accept())
            page.get_by_role("button", name="Hapus chat").click()
            page.reload()
            expect(page.locator("#chat .bubble")).to_have_count(0)
            expect(page.locator("#answer")).to_contain_text("Balasan sintetis")
        finally:
            release.set()


def check_delete_dialog(page, url, store):
    page.goto(url + "/riwayat")
    expect(page.get_by_role("columnheader", name="Sesi", exact=True)).to_have_count(0)
    expect(page.locator('#export-form [value="session_id"]')).to_have_count(0)
    trigger = page.get_by_role("button", name="Hapus semua kejadian")
    dialog = page.get_by_role("dialog", name="Hapus semua kejadian?")
    trigger.click()
    expect(dialog).to_be_visible()
    cancel = dialog.get_by_role("button", name="Batal")
    expect(cancel).to_be_focused()
    cancel.click()
    expect(dialog).not_to_be_visible()
    expect(trigger).to_be_focused()
    expect(page.locator(".row-count")).to_contain_text("137")

    trigger.click()
    page.route("**/api/events", lambda route: route.fulfill(
        status=409, json={"error": "Hentikan sesi sebelum menghapus riwayat kejadian."},
    ), times=1)
    confirm = dialog.get_by_role("button", name="Hapus kejadian")
    confirm.click()
    expect(dialog.get_by_role("alert")).to_contain_text("Hentikan sesi")
    expect(confirm).to_be_enabled()
    confirm.click()
    expect(page.locator(".empty-table")).to_contain_text("Belum ada kejadian")
    with store.connection() as db:
        assert db.execute("SELECT count(*) FROM events").fetchone()[0] == 0
        assert db.execute("SELECT count(*) FROM sessions").fetchone()[0] > 0


def check_alarm_change(page, url):
    page.add_init_script("""window.tones = [];
      window.AudioContext = class extends window.AudioContext {
        createOscillator() {
          const oscillator = super.createOscillator();
          const start = oscillator.start.bind(oscillator);
          oscillator.start = (...args) => { tones.push(oscillator.type); start(...args); };
          return oscillator;
        }
      };""")
    alarm = {"alarm_volume":50, "alarm_enabled":True, "alarm_file":"",
             "alarm_sound":"beep", "alarm_freq":900, "alarm_interval_ms":600}
    status = {"running":False, "status":"NONAKTIF", "alarm":alarm, "error":""}

    def begin(route):
        status.update(running=True, status="NGANTUK")
        route.fulfill(json={"ok": True})

    page.route("**/api/status", lambda route: route.fulfill(json=status))
    page.route("**/api/start", begin)
    page.goto(url)
    page.get_by_role("button", name="Mulai pantau").click()
    page.wait_for_function("tones.includes('sine')")
    alarm["alarm_sound"] = "pulse"
    page.wait_for_function("tones.includes('square')")
    expect(page.locator("#alarm-note")).to_be_hidden()
    expect(page.get_by_role("button", name="Aktifkan suara alarm")).to_have_count(0)


def check_live_table(page, url, store, session, start):
    page.goto(url)
    page.locator(".pager [rel=next]").click()
    expect(page.locator(".row-count")).to_contain_text("11–20 dari 137")
    first_row = page.locator("tbody tr").first.inner_text()
    page.locator(".bin-details summary").click()
    bins = page.locator("[data-bins]")
    bins.select_option(index=1)
    bins.focus()
    chosen = bins.input_value()
    with store.connection() as db:
        event = db.execute(
            "INSERT INTO events(ts,tipe,session_id,duration,value,detail) VALUES(?,?,?,?,?,?)",
            (stamp(start+2000),"MENGUAP",session,1.4,.7,"Tambahan saat halaman terbuka"),
        ).lastrowid
    try:
        expect(page.locator(".chart-insight")).to_contain_text("138 kejadian",timeout=8000)
        expect(bins).to_be_focused()
        expect(bins).to_have_value(chosen)
        expect(page.locator(".row-count")).to_contain_text("11–20 dari 137")
        assert page.locator("tbody tr").first.inner_text() == first_row
        page.get_by_role("button",name="Lihat 1 kejadian baru").click()
        expect(page.locator(".row-count")).to_contain_text("1–10 dari 138")
        expect(page.locator("tbody tr").first).to_contain_text("Tambahan saat halaman terbuka")
        expect(page.locator(".chart-insight")).to_contain_text("138 kejadian")
        expect(page.locator("tbody tr")).to_have_count(10)
    finally:
        with store.connection() as db:
            db.execute("DELETE FROM events WHERE id=?",(event,))


def check(port, screenshots, store, session, start, browser_channel):
    url = f"http://127.0.0.1:{port}"
    errors = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel=browser_channel, headless=True)
        for width, height in [(1366,768),(768,1024),(390,844),(360,740)]:
            page = browser.new_page(viewport={"width":width,"height":height},locale="id-ID")
            page.on("pageerror",lambda exc:errors.append(str(exc)))
            page.goto(url)
            expect(page.locator("#status")).to_have_text("Kamera nonaktif")
            expect(page.locator("#counts .metrics dd").first).to_have_text("69")
            page.evaluate("document.fonts.ready")
            check_layout(page)
            check_sidebar(page, url, mobile=width <= 768)
            if screenshots:
                page.screenshot(path=screenshots/f"dashboard-{width}.png",full_page=True)
            page.get_by_role("link",name="Riwayat",exact=True).click()
            expect(page.locator("tbody tr")).to_have_count(10)
            if width <= 390:
                expect(page.locator("#scroll-hint")).to_be_visible()
            page.get_by_role("link",name="Berikutnya").click()
            expect(page.locator(".row-count")).to_contain_text("11–20 dari 137")
            page.locator("#export summary").click()
            expect(page.locator("#preview")).to_contain_text("137 kejadian")
            if screenshots:
                page.screenshot(path=screenshots/f"riwayat-{width}.png",full_page=True)
            exp = page.locator("#export-form")
            exp.locator("[name=tipe]").select_option("MENGUAP")
            expect(page.locator("#preview")).to_contain_text("68 kejadian")
            for value in ("summary","insight","table"):
                exp.locator(f"[value={value}]").uncheck()
            for box in page.locator("#pdf-columns input").all():
                expect(box).to_be_disabled()
            expect(page.locator("#download")).to_be_enabled()
            with page.expect_download() as dl:
                page.locator("#download").click()
            assert dl.value.suggested_filename.endswith("_WIB.pdf")
            exp.locator("[value=chart]").uncheck()
            expect(page.locator("#preview")).to_contain_text("Pilih minimal satu bagian")
            expect(page.locator("#download")).to_be_disabled()
            exp.locator("[value=table]").check()
            exp.locator("[name=period]").select_option("custom")
            expect(exp.locator("[name=start]")).to_be_visible()
            for box in exp.locator("[name=column]").all():
                box.uncheck()
            expect(page.locator("#preview")).to_contain_text("Pilih minimal satu kolom")
            exp.locator("[name=column]").first.check()
            check_layout(page)
            page.locator(".page-size select").select_option("25")
            expect(page.locator("tbody tr")).to_have_count(25)
            expect(page.locator(".row-count")).to_contain_text("1–25 dari 137")
            page.locator(".trend-options summary").click()
            page.locator("#history-filter [name=tipe]").select_option("MENGUAP")
            page.get_by_role("button",name="Terapkan filter").click()
            expect(page.locator(".row-count")).to_contain_text("dari 68")
            expect(page.locator("#preview")).to_contain_text("68 kejadian")
            expect(exp.locator("[name=tipe]")).to_have_value("MENGUAP")
            page.get_by_role("link",name="Analisis AI").click()
            check_layout(page)
            page.get_by_role("link",name="Pengaturan").click()
            check_layout(page)
            page.close()
            print(f"Dashboard, riwayat, ekspor, analisis, pengaturan: {width} x {height} OK")

        page = browser.new_page()
        page.on("pageerror",lambda exc:errors.append(str(exc)))
        check_ai_navigation(page, url)
        print("Chat dan analisis bertahan saat pindah halaman, ganti filter, dan reload.")
        for path in ("/","/riwayat"):
            check_live_table(page,url+path,store,session,start)
        print("Tren langsung, fokus interval, dan pagination saat ada kejadian baru OK")
        page.add_init_script("""window.audioLog = [];
            window.Audio = class {
              play(){ audioLog.push('play'); return Promise.resolve(); }
              pause(){ audioLog.push('stop'); }
            };""")
        status = {"running":True,"status":"NGANTUK","alarm":{"alarm_volume":50,"alarm_enabled":True,
                  "alarm_file":"alarm.ogg","alarm_sound":"custom","alarm_interval_ms":600}}
        failed = False
        def status_route(route):
            if failed:
                route.abort()
            else:
                route.fulfill(json=status)
        page.route("**/api/status",status_route)
        page.goto(url+"/pengaturan")
        page.wait_for_function("audioLog.includes('play')")
        status["status"] = "NORMAL"
        page.wait_for_function("audioLog.at(-1)==='stop'")
        status["status"] = "NGANTUK"
        page.wait_for_function("audioLog.at(-1)==='play'")
        failed = True
        page.wait_for_function("audioLog.at(-1)==='stop'")
        plays = page.evaluate("audioLog.length")
        page.wait_for_timeout(1250)
        assert page.evaluate("audioLog.length")==plays
        page.close()
        page = browser.new_page()
        check_alarm_change(page, url)
        page.close()
        page = browser.new_page()
        check_delete_dialog(page, url, store)
        page.close()
        page = browser.new_page()
        check_camera_preview(page, url)
        page.close()
        browser.close()
        assert not errors, errors
        print("Alarm file kustom berhenti setelah kondisi selesai dan saat server tidak terjangkau.")
        print("Mulai pantau dan ganti nada alarm bekerja tanpa tombol suara tambahan.")
        print("Dialog hapus riwayat diuji untuk batal, kegagalan, dan penghapusan data sintetis.")
        print("Gambar 16:9 memenuhi panel webcam pada desktop dan ponsel. Mode layar penuh diuji.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--screenshots", type=Path)
    parser.add_argument("--browser", choices=("chrome", "msedge"), default="chrome")
    args = parser.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    with tempfile.TemporaryDirectory() as directory:
        app = create_app(Path(directory))
        store = app.extensions["melek_store"]
        today = datetime.now(WIB).replace(hour=0,minute=0,second=0,microsecond=0).timestamp()
        session = store.start(today)
        store.checkpoint(session,today+2520,[],finish=True)
        with store.connection() as db:
            db.executemany("INSERT INTO events(ts,tipe,session_id,duration,value,detail) VALUES(?,?,?,?,?,?)",
                           [(stamp(today+i*10),"MENGUAP" if i%2 else "NGANTUK",session,
                             1.8,.7 if i%2 else .15,"MAR > 0.60" if i%2 else "EAR < 0.20") for i in range(137)])
        server = make_server("127.0.0.1",0,app,threaded=True)
        thread = Thread(target=server.serve_forever,daemon=True)
        thread.start()
        try:
            check(server.server_port, args.screenshots, store, session, today, args.browser)
        finally:
            server.shutdown()
            thread.join()
            server.server_close()
