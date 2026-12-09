"""Transactional execution-control ledger. No provider or subprocess calls.

All operations require a trusted controller and a single durable SQLite volume.
The database must never be writable by the coding agent. This module is not an
activation gate and must not be connected to real execution until qualified.
"""
from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

class Denied(RuntimeError):
    """A lifecycle or resource constraint rejected the operation."""

SCHEMA = """
CREATE TABLE IF NOT EXISTS control (
    id INTEGER PRIMARY KEY CHECK(id=1), stopped INTEGER NOT NULL CHECK(stopped IN (0,1))
);
INSERT OR IGNORE INTO control VALUES (1,1);
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY, request_id TEXT UNIQUE NOT NULL, task_id TEXT NOT NULL,
    started INTEGER NOT NULL, deadline INTEGER NOT NULL, day TEXT NOT NULL, month TEXT NOT NULL,
    seconds_reserved INTEGER NOT NULL CHECK(seconds_reserved>0),
    repairs INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('active','interrupted','passed','failed','cancelled')),
    evidence TEXT NOT NULL DEFAULT ''
);
CREATE UNIQUE INDEX IF NOT EXISTS only_one_unsettled ON runs((1))
WHERE status IN ('active','interrupted');
CREATE TABLE IF NOT EXISTS events (
    seq INTEGER PRIMARY KEY AUTOINCREMENT, at INTEGER NOT NULL,
    kind TEXT NOT NULL, run_id TEXT, detail TEXT NOT NULL
);
"""

class Ledger:
    def __init__(self, path: Path, *, daily_runs: int = 2, run_seconds: int = 1200,
                 monthly_seconds: int = 20 * 60 * 2 * 31, repairs: int = 3):
        for value, maximum in ((daily_runs,2),(run_seconds,1200),
                               (monthly_seconds,74400),(repairs,3)):
            if type(value) is not int or not 1 <= value <= maximum:
                raise Denied("Invalid resource ceiling")
        self.path = path
        self.daily_runs, self.run_seconds = daily_runs, run_seconds
        self.monthly_seconds, self.repairs = monthly_seconds, repairs
        db = self._connect()
        try:
            db.executescript(SCHEMA)
        finally:
            db.close()

    def _connect(self):
        db = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA synchronous=FULL")
        return db

    @contextmanager
    def _tx(self):
        db = self._connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    @staticmethod
    def _event(db, now, kind, run_id=None, detail=""):
        db.execute("INSERT INTO events(at,kind,run_id,detail) VALUES(?,?,?,?)",
                   (now,kind,run_id,detail))

    @staticmethod
    def _now(now):
        if type(now) is not int or now < 0:
            raise Denied("Expected UTC epoch seconds")
        return now

    @staticmethod
    def _get(db, run_id):
        row = db.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
        if row is None:
            raise Denied("Unknown run")
        return row

    @staticmethod
    def _check_open(db):
        if db.execute("SELECT stopped FROM control WHERE id=1").fetchone()[0]:
            raise Denied("Emergency stop engaged")

    def set_stop(self, stopped: bool, now: int, reason: str):
        self._now(now)
        if type(stopped) is not bool or not isinstance(reason,str) or not reason.strip():
            raise Denied("Explicit stop state and reason required")
        with self._tx() as db:
            db.execute("UPDATE control SET stopped=? WHERE id=1", (int(stopped),))
            self._event(db,now,"stop" if stopped else "resume",detail=reason)

    def claim(self, task_id: str, request_id: str, now: int) -> str:
        self._now(now)
        if not all(isinstance(x,str) and 0 < len(x) <= 128 for x in (task_id,request_id)):
            raise Denied("Invalid task or request identity")
        stamp = datetime.fromtimestamp(now,timezone.utc)
        day, month = stamp.date().isoformat(), stamp.strftime("%Y-%m")
        # Reserve the full run duration up front, including crashes and failures.
        # Never allow a run to span the UTC accounting boundary.
        seconds = min(self.run_seconds,86400-(now % 86400))
        with self._tx() as db:
            self._check_open(db)
            old = db.execute("SELECT * FROM runs WHERE request_id=?",(request_id,)).fetchone()
            if old:
                raise Denied("Request already recorded; inspect its existing run instead")
            if db.execute("SELECT 1 FROM runs WHERE status IN ('active','interrupted')").fetchone():
                raise Denied("Another run is active or requires reconciliation")
            if db.execute("SELECT 1 FROM runs WHERE task_id=? AND status='passed'",(task_id,)).fetchone():
                raise Denied("Task already passed")
            count = db.execute("SELECT COUNT(*) FROM runs WHERE day=?",(day,)).fetchone()[0]
            used = db.execute("SELECT COALESCE(SUM(seconds_reserved),0) FROM runs WHERE month=?",
                              (month,)).fetchone()[0]
            if count >= self.daily_runs or used + seconds > self.monthly_seconds:
                raise Denied("Resource allowance exhausted")
            run_id = uuid.uuid4().hex
            db.execute("""INSERT INTO runs(id,request_id,task_id,started,deadline,day,month,
                          seconds_reserved,status) VALUES(?,?,?,?,?,?,?,?, 'active')""",
                       (run_id,request_id,task_id,now,now+seconds,day,month,seconds))
            self._event(db,now,"claimed",run_id)
            return run_id

    def _active(self, db, run_id, now):
        self._check_open(db)
        row = self._get(db,run_id)
        if row["status"] != "active" or not row["started"] <= now < row["deadline"]:
            raise Denied("Run is not within its active lease")
        return row

    def authorize_step(self, run_id: str, now: int):
        self._now(now)
        with self._tx() as db:
            self._active(db,run_id,now)
            self._event(db,now,"step-authorized",run_id)

    def reserve_repair(self, run_id: str, now: int):
        self._now(now)
        with self._tx() as db:
            row = self._active(db,run_id,now)
            if row["repairs"] >= self.repairs:
                raise Denied("Repair allowance exhausted")
            db.execute("UPDATE runs SET repairs=repairs+1 WHERE id=?",(run_id,))
            self._event(db,now,"repair-reserved",run_id)

    def recover(self, now: int) -> list[str]:
        self._now(now)
        with self._tx() as db:
            rows = db.execute("SELECT id FROM runs WHERE status='active' AND deadline<=?",
                              (now,)).fetchall()
            ids = [row["id"] for row in rows]
            for run_id in ids:
                db.execute("UPDATE runs SET status='interrupted' WHERE id=?",(run_id,))
                self._event(db,now,"interrupted",run_id)
            return ids

    def settle(self, run_id: str, now: int, status: str, evidence: str):
        """Trusted controller only. Evidence must establish termination and outcome."""
        self._now(now)
        if status not in ("passed","failed","cancelled") or not isinstance(evidence,str) or not evidence.strip():
            raise Denied("Terminal outcome and evidence required")
        with self._tx() as db:
            row = self._get(db,run_id)
            if row["status"] not in ("active","interrupted") or now < row["started"]:
                raise Denied("Run cannot be settled")
            if status == "passed":
                self._active(db,run_id,now)
            db.execute("UPDATE runs SET status=?,evidence=? WHERE id=?",(status,evidence,run_id))
            self._event(db,now,status,run_id,evidence)

    def snapshot(self) -> dict:
        with self._tx() as db:
            return {"stopped":bool(db.execute("SELECT stopped FROM control").fetchone()[0]),
                    "runs":[dict(r) for r in db.execute("SELECT * FROM runs ORDER BY started,id")],
                    "events":[dict(r) for r in db.execute("SELECT * FROM events ORDER BY seq")]}
