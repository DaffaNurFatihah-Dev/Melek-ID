"""Uji browser lokal secara headless. Jalankan dengan python -m tests.browser_check."""
import argparse
import logging
import tempfile
from datetime import datetime
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright
from werkzeug.serving import make_server

from app import create_app
from core.store import WIB, stamp


def check_layout(page):
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), page.url
    links = page.locator("nav a").all()
    for left, right in zip(links, links[1:]):
        a, b = left.bounding_box(), right.bounding_box()
        assert b["x"] >= a["x"]+a["width"]-1 or b["y"] >= a["y"]+a["height"]-1
    assert page.locator("h1").is_visible()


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
        for width, height in [(1366,768),(390,844),(360,740)]:
            page = browser.new_page(viewport={"width":width,"height":height},locale="id-ID")
            page.on("pageerror",lambda exc:errors.append(str(exc)))
            page.goto(url)
            expect(page.locator("#status")).to_have_text("Kamera nonaktif")
            expect(page.locator("#counts .metrics dd").first).to_have_text("69")
            page.evaluate("document.fonts.ready")
            check_layout(page)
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
        browser.close()
        assert not errors, errors
        print("Alarm file kustom berhenti setelah kondisi selesai dan saat server tidak terjangkau.")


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
