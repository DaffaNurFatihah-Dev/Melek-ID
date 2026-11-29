"""SQLite lokal. Timestamp baru ditulis sebagai waktu sipil WIB untuk kompatibilitas riwayat."""
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone

WIB = timezone(timedelta(hours=7))


def stamp(epoch):
    return datetime.fromtimestamp(epoch, WIB).replace(tzinfo=None).isoformat(" ")


class Store:
    def __init__(self, path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("BEGIN IMMEDIATE")
            db.execute("""CREATE TABLE IF NOT EXISTS sessions(
                id INTEGER PRIMARY KEY, started TEXT NOT NULL, last_seen TEXT NOT NULL, ended TEXT)""")
            db.execute("""CREATE TABLE IF NOT EXISTS events(
                id INTEGER PRIMARY KEY, ts TEXT DEFAULT (datetime('now','+7 hours')), tipe TEXT, detail TEXT)""")
            existing = {r["name"] for r in db.execute("PRAGMA table_info(events)")}
            for column, kind in [("session_id", "INTEGER REFERENCES sessions(id)"),
                                 ("duration", "REAL"), ("value", "REAL")]:
                if column not in existing:
                    db.execute(f"ALTER TABLE events ADD COLUMN {column} {kind}")
            db.execute("CREATE INDEX IF NOT EXISTS event_time ON events(ts, id)")
            db.execute("CREATE UNIQUE INDEX IF NOT EXISTS episode ON events(session_id, ts, tipe)")
            db.execute("UPDATE sessions SET ended=last_seen WHERE ended IS NULL")

    @contextmanager
    def connection(self):
        with closing(sqlite3.connect(self.path, timeout=10)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            with db:
                yield db

    def start(self, epoch):
        ts = stamp(epoch)
        with self.connection() as db:
            return db.execute("INSERT INTO sessions(started,last_seen) VALUES (?,?)", (ts, ts)).lastrowid

    def checkpoint(self, session, epoch, episodes, *, finish=False):
        ts = stamp(epoch)
        with self.connection() as db:
            db.execute("UPDATE sessions SET last_seen=?, ended=? WHERE id=?", (ts, ts if finish else None, session))
            db.executemany("""INSERT INTO events(session_id,ts,tipe,duration,value,detail) VALUES (?,?,?,?,?,?)
                ON CONFLICT(session_id,ts,tipe) DO UPDATE SET duration=excluded.duration,value=excluded.value""",
                [(session, stamp(e.start), e.kind, e.duration, e.extreme, e.note) for e in episodes])

    def clear_events(self):
        with self.connection() as db:
            db.execute("DELETE FROM events")
