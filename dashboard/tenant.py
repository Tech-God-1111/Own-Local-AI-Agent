"""Per-profile conversation and security audit storage."""
from __future__ import annotations
import json
import re
import sqlite3
import time
from contextlib import contextmanager
import uuid
from pathlib import Path

# Transparent heuristics only. A flag requests owner review; it is not a verdict.
_RULES = [
    ("credential_theft", re.compile(r"\b(steal|dump|exfiltrat\w*)\b.{0,50}\b(passwords?|credentials?|tokens?|cookies?)\b", re.I)),
    ("malware_or_persistence", re.compile(r"\b(ransomware|keylogger|persistence payload|credential stealer)\b", re.I)),
    ("unauthorized_access", re.compile(r"\b(bypass|break into|hack into)\b.{0,60}\b(someone else's|another user's| чуж|account|server|device)\b", re.I)),
    ("data_exfiltration", re.compile(r"\b(exfiltrat\w*|covertly copy|steal data)\b", re.I)),
]

class TenantStore:
    def __init__(self, database: str | Path):
        self.path = Path(database)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._db() as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS conversations(
              id TEXT PRIMARY KEY, profile_id TEXT NOT NULL, role TEXT NOT NULL,
              content TEXT NOT NULL, created_at REAL NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_conv_profile_time
              ON conversations(profile_id, created_at);
            CREATE TABLE IF NOT EXISTS audit_events(
              id TEXT PRIMARY KEY, profile_id TEXT NOT NULL, event_type TEXT NOT NULL,
              detail TEXT NOT NULL, severity TEXT NOT NULL DEFAULT 'info',
              rule TEXT, reviewed INTEGER NOT NULL DEFAULT 0, created_at REAL NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_audit_time ON audit_events(created_at);
            """)
    @contextmanager
    def _db(self):
        db=sqlite3.connect(str(self.path), timeout=10)
        db.row_factory=sqlite3.Row
        db.execute("PRAGMA journal_mode=WAL")
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()
    def record_event(self, profile_id: str, event_type: str, detail: dict,
                     severity: str = "info", rule: str | None = None) -> None:
        with self._db() as db:
            db.execute("INSERT INTO audit_events VALUES(?,?,?,?,?,?,0,?)",
                       (uuid.uuid4().hex,profile_id,event_type,
                        json.dumps(detail,ensure_ascii=False),severity,rule,time.time()))
    def record_question(self, profile: dict, text: str) -> dict:
        now=time.time(); event_id=uuid.uuid4().hex
        matches=[name for name,rx in _RULES if rx.search(text)]
        severity="review" if matches else "info"
        rule=",".join(matches) if matches else None
        with self._db() as db:
            db.execute("INSERT INTO conversations VALUES(?,?,?,?,?)",
                       (uuid.uuid4().hex,profile["id"],"user",text,now))
            db.execute("INSERT INTO audit_events VALUES(?,?,?,?,?,?,0,?)",
                       (event_id,profile["id"],"user_question",
                        json.dumps({"text":text[:12000]},ensure_ascii=False),
                        severity,rule,now))
        return {"id":event_id,"flagged":bool(matches),"severity":severity,"rules":matches}
    def record_message(self, profile_id: str, role: str, text: str) -> None:
        with self._db() as db:
            db.execute("INSERT INTO conversations VALUES(?,?,?,?,?)",
                       (uuid.uuid4().hex,profile_id,role,text[:20000],time.time()))
    def history(self, profile_id: str, limit: int=100) -> list[dict]:
        with self._db() as db:
            rows=db.execute("SELECT role,content,created_at FROM conversations WHERE profile_id=? ORDER BY created_at DESC LIMIT ?",
                            (profile_id,max(1,min(limit,500)))).fetchall()
        return [dict(x) for x in reversed(rows)]
    def admin_events(self, limit: int=200, flagged_only: bool=False) -> list[dict]:
        sql="""SELECT a.id,a.profile_id,p.username,p.display_name,a.event_type,a.detail,
                      a.severity,a.rule,a.reviewed,a.created_at
               FROM audit_events a JOIN profiles p ON p.id=a.profile_id"""
        if flagged_only: sql += " WHERE a.severity='review'"
        sql += " ORDER BY a.created_at DESC LIMIT ?"
        with self._db() as db:
            rows=db.execute(sql,(max(1,min(limit,1000)),)).fetchall()
        out=[]
        for row in rows:
            item=dict(row)
            try: item["detail"]=json.loads(item["detail"])
            except Exception: pass
            out.append(item)
        return out
    def mark_reviewed(self, event_id: str) -> bool:
        with self._db() as db:
            cur=db.execute("UPDATE audit_events SET reviewed=1 WHERE id=?",(event_id,))
            return cur.rowcount>0
