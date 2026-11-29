"""Satu rentang waktu WIB dan satu snapshot SQLite untuk tren, tabel, AI, dan PDF."""
from datetime import datetime, timedelta
from math import ceil

from .database import WIB

KINDS = {"NGANTUK": "Indikasi kantuk", "MENGUAP": "Menguap"}
PERIODS = {"active": "Sesi aktif", "today": "Hari ini", "7d": "7 hari terakhir",
           "30d": "30 hari terakhir", "custom": "Rentang khusus"}
INTERVALS = {"auto": "Otomatis", "minute": "Menit", "hour": "Jam", "day": "Hari"}
STEPS = {"minute": 60, "hour": 3600, "day": 86400}
COLUMNS = {"ts": "Waktu mulai", "session_id": "Sesi", "tipe": "Jenis kejadian",
           "duration": "Durasi", "value": "EAR / MAR", "detail": "Detail"}
SECTIONS = {"summary": "Ringkasan statistik", "insight": "Insight", "chart": "Grafik tren", "table": "Tabel detail"}
SIZES = (10, 25, 50, 100)


class FilterError(ValueError):
    pass


def duration(seconds):
    if seconds is None:
        return "—"
    if 0 < seconds < 1:
        return "< 1 dtk"
    h, rest = divmod(int(seconds), 3600)
    m, s = divmod(rest, 60)
    parts = []
    if h:
        parts.append(f"{h} jam")
    if m:
        parts.append(f"{m} mnt")
    if s or not parts:
        parts.append(f"{s} dtk")
    return " ".join(parts)


def cell(row, key):
    v = row[key]
    if v is None or v == "":
        return "—"
    if key == "duration":
        return f"{v:.2f} dtk".replace(".", ",")
    if key == "value":
        return ("EAR " if row["tipe"] == "NGANTUK" else "MAR ") + f"{v:.3f}".replace(".", ",")
    if key == "tipe":
        return KINDS.get(v, v)
    if key == "ts":
        return v[:19]
    if key == "session_id":
        return f"#{v}"
    return str(v)


def bounds(db, args, active, now):
    period = args.get("period", "today")
    if period not in PERIODS:
        raise FilterError("Pilih periode yang tersedia.")
    day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    if period == "custom":
        try:
            start, end = [datetime.fromisoformat(args[k]) for k in ("start", "end")]
            if any(d.tzinfo or not 1900 <= d.year <= 9900 for d in (start, end)) or end <= start:
                raise ValueError
        except (KeyError, TypeError, ValueError):
            raise FilterError("Isi tanggal dan jam WIB. Waktu selesai harus setelah waktu mulai.") from None
    elif period == "active":
        row = db.execute("SELECT started,last_seen FROM sessions WHERE id=? AND ended IS NULL", (active,)).fetchone()
        if row is None:
            return now, now, "Sesi aktif · belum ada sesi (WIB)"
        start, last = map(datetime.fromisoformat, row)
        end = last + timedelta(microseconds=1)
    else:
        days = {"today": 1, "7d": 7, "30d": 30}[period]
        start, end = day-timedelta(days=days-1), day+timedelta(days=1)
    if period in ("today", "7d", "30d"):
        last_day = end - timedelta(days=1)
        label = f"{start:%d/%m/%Y}"
        if last_day != start:
            label += f" – {last_day:%d/%m/%Y}"
    else:
        clock = "%H:%M:%S" if period == "active" or start.second or end.second else "%H:%M"
        last_fmt = clock if start.date() == end.date() else "%d/%m/%Y " + clock
        label = f"{start:%d/%m/%Y} {start.strftime(clock)} – {end.strftime(last_fmt)}"
    return start, end, label + " WIB"


def aligned(dt, unit):
    if unit == "day":
        dt = dt.replace(hour=0)
    if unit != "minute":
        dt = dt.replace(minute=0)
    return dt.replace(second=0, microsecond=0)


def report(store, args, active=None, *, page=1, size=10, all_rows=False, include_rows=True, now=None):
    kind = args.get("tipe", "")
    if kind and kind not in KINDS:
        raise FilterError("Jenis kejadian tidak dikenal.")
    unit = args.get("interval", "auto")
    if unit not in INTERVALS:
        raise FilterError("Interval tidak dikenal.")
    if size not in SIZES:
        raise FilterError("Pilih 10, 25, 50, atau 100 baris.")
    now = now or datetime.now(WIB).replace(tzinfo=None)
    with store.connection() as db:
        db.execute("BEGIN")
        start, end, label = bounds(db, args, active, now)
        span = (end-start).total_seconds()
        if unit == "auto":
            unit = "minute" if span <= 7200 else "hour" if span <= 172800 else "day"
        step = STEPS[unit]
        base = aligned(start, unit)
        n = ceil((end-base).total_seconds()/step) if span else 0
        if n > 480:
            raise FilterError("Lebih dari 480 titik. Perbesar interval atau persingkat rentang waktu.")
        bins = []
        for i in range(n):
            t = base + timedelta(seconds=i*step)
            label_fmt = "%d/%m/%y" if unit == "day" else "%d/%m %H:%M"
            bins.append(dict(label=t.strftime(label_fmt), start=t.isoformat(" "), NGANTUK=0, MENGUAP=0,
                             seconds=0.0, monitored=False, legacy=0, total=0))
        time_args = [start.isoformat(" "), end.isoformat(" ")]
        where, params = "ts>=? AND ts<?", time_args.copy()
        session_where, session_args = "last_seen>=? AND started<?", time_args.copy()
        if args.get("period") == "active":
            where += " AND session_id=?"
            params.append(active)
            session_where += " AND id=?"
            session_args.append(active)
        if kind:
            where += " AND tipe=?"
            params.append(kind)
        # Awalan timestamp menyelaraskan grup SQL dengan batas interval WIB.
        prefix = {"minute": 16, "hour": 13, "day": 10}[unit]
        lookup = {b["start"][:prefix]: b for b in bins}
        for r in db.execute(f"""SELECT substr(ts,1,?) bucket, tipe, count(*) n,
                              sum(session_id IS NULL) old FROM events WHERE {where} GROUP BY bucket,tipe""",
                            [prefix, *params]):
            b = lookup[r["bucket"]]
            b[r["tipe"]] = b.get(r["tipe"], 0) + r["n"]
            b["total"] += r["n"]
            b["legacy"] += r["old"]
        for r in db.execute(f"SELECT started,last_seen FROM sessions WHERE {session_where}", session_args):
            a = max(start, datetime.fromisoformat(r["started"]))
            z = min(end, datetime.fromisoformat(r["last_seen"]))
            first = int((a-base).total_seconds()//step)
            last = min(n-1, int((z-base).total_seconds()//step))
            for i in range(first, last+1):
                left = base + timedelta(seconds=i*step)
                overlap = (min(z, left+timedelta(seconds=step))-max(a, left)).total_seconds()
                bins[i]["seconds"] += max(0, overlap)
                bins[i]["monitored"] = True
        total = sum(b["total"] for b in bins)
        pages = max(1, ceil(total/size))
        page = min(max(1, page), pages)
        rows = []
        if include_rows:
            limit = "" if all_rows else " LIMIT ? OFFSET ?"
            paging = [] if all_rows else [size, (page-1)*size]
            rows = [dict(r) for r in db.execute(f"SELECT * FROM events WHERE {where} ORDER BY ts DESC,id DESC{limit}",
                                                params+paging)]
    seconds = sum(b["seconds"] for b in bins)
    monitored = any(b["monitored"] for b in bins)
    legacy = sum(b["legacy"] for b in bins)
    state = (f"{total} kejadian" if total else "Dipantau tanpa kejadian yang cocok" if monitored
             else "Belum ada pemantauan pada periode ini")
    if total:
        peak = max(bins, key=lambda b: b["total"])
        left = max(start, datetime.fromisoformat(peak["start"]))
        right = min(end, datetime.fromisoformat(peak["start"]) + timedelta(seconds=step))
        if unit == "day" and right-left == timedelta(days=1):
            window = f"{left:%d/%m/%Y}"
        elif left.date() == right.date():
            window = f"{left:%d/%m}, {left:%H.%M}–{right:%H.%M} WIB"
        else:
            window = f"{left:%d/%m %H.%M}–{right:%d/%m %H.%M} WIB"
        coverage = "Kamera aktif " + duration(peak["seconds"]) if peak["monitored"] else "Durasi kamera tidak tercatat"
        insight = f"Puncak pada {window} dengan {peak['total']} kejadian. {coverage}."
    else:
        insight = (f"Kamera aktif {duration(seconds)} tanpa kejadian yang cocok." if monitored
                   else "Belum ada sesi kamera yang tercatat pada periode ini.")
    return dict(period=args.get("period", "today"), label=label, tipe=kind, start=start.isoformat(" "),
                end=end.isoformat(" "), interval=unit, bins=bins, totals={k: sum(b[k] for b in bins) for k in KINDS},
                total=total, monitored=monitored, seconds=seconds, legacy=legacy, state=state, insight=insight,
                rows=rows, page=page, size=size, pages=pages, first=(page-1)*size+1 if total else 0,
                last=min(page*size,total))


def selection(args):
    sections = args.getlist("section")
    columns = args.getlist("column")
    if not sections or any(s not in SECTIONS for s in sections):
        raise FilterError("Pilih minimal satu bagian laporan yang tersedia.")
    if "table" in sections and (not columns or any(c not in COLUMNS for c in columns)):
        raise FilterError("Pilih minimal satu kolom tabel yang tersedia.")
    return [s for s in SECTIONS if s in sections], [c for c in COLUMNS if c in columns]
