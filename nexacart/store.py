"""Local SQLite operational events and review queue; never stores raw prompts."""
from pathlib import Path
import sqlite3
from datetime import datetime,timezone
import json

class Store:
    def __init__(self,path):
        self.path=Path(path)
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with self.connect() as c:
            c.executescript("""
            CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, at TEXT, route TEXT, reason TEXT, latency REAL, tokens INTEGER, verified INTEGER, refs TEXT);
            CREATE TABLE IF NOT EXISTS tickets(id INTEGER PRIMARY KEY, at TEXT, reason TEXT, refs TEXT, status TEXT DEFAULT 'Open');
            """)
            if "trace_id" not in {r[1] for r in c.execute("PRAGMA table_info(events)")}:
                c.execute("ALTER TABLE events ADD COLUMN trace_id TEXT")
    def connect(self):return sqlite3.connect(self.path,timeout=10)
    @staticmethod
    def now():return datetime.now(timezone.utc).isoformat(timespec="seconds")
    def record(self,reply):
        refs=json.dumps([r for r,_ in reply.evidence])
        with self.connect() as c:
            row=c.execute("INSERT INTO events(at,route,reason,latency,tokens,verified,refs,trace_id) VALUES (?,?,?,?,?,?,?,?)",(self.now(),reply.route,reply.reason,reply.latency_ms,reply.tokens,int(reply.verified),refs,reply.trace_id))
            return row.lastrowid
    def ticket(self,reason,refs):
        with self.connect() as c:
            return c.execute("INSERT INTO tickets(at,reason,refs) VALUES (?,?,?)",(self.now(),reason,json.dumps(refs))).lastrowid
    def close(self,ticket):
        with self.connect() as c:c.execute("UPDATE tickets SET status='Closed' WHERE id=?",(int(ticket),))
    def tickets(self):
        with self.connect() as c:return c.execute("SELECT id,at,reason,refs,status FROM tickets ORDER BY id DESC").fetchall()
    def events(self):
        with self.connect() as c:return c.execute("SELECT at,route,reason,latency,tokens,verified,refs,trace_id FROM events ORDER BY id DESC").fetchall()
