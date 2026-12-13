"""Private, host-independent snapshots. No database lock is held during a gate or network call."""
from __future__ import annotations

import json
import os
import re
import sqlite3
import time
import uuid
from contextlib import closing
from pathlib import Path


def database() -> sqlite3.Connection:
    root = Path(os.environ.get("HGA_STATE_DIR") or Path.home() / ".hga" / "state").expanduser()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    db = sqlite3.connect(root / "issues.sqlite3", timeout=10)
    db.execute("""CREATE TABLE IF NOT EXISTS snapshots (
        repo TEXT, issue INTEGER, run TEXT, revision INTEGER, updated INTEGER, body TEXT NOT NULL,
        PRIMARY KEY (repo, issue, run, revision)
    )""")
    return db


def key(repo: str, num: int) -> tuple[str, int]:
    if (not re.fullmatch(r"[a-zA-Z0-9_-]+/[a-zA-Z0-9_.-]+", repo)
            or repo.split("/")[1] in (".", "..") or not 0 < num < 2**63):
        raise RuntimeError("expected owner/repo and a positive issue number")
    return repo.lower(), num


def runs(repo: str, num: int) -> list[dict]:
    identity = key(repo, num)
    with closing(database()) as db:
        return [dict(run=r, revision=v, updatedAt=t) for r, v, t in db.execute(
            """SELECT run, MAX(revision), updated FROM snapshots WHERE repo=? AND issue=?
               GROUP BY run ORDER BY updated DESC, run""", identity)]


class Run:
    def __init__(self, identity, run, revision, state, evidence):
        self.identity = identity
        self.run = run
        self.revision = revision
        self.state = state
        self.evidence = evidence

    @classmethod
    def start(cls, repo, num, verb, count, schema):
        identity = key(repo, num)
        issue = f"{identity[0]}#{num}"
        now = time.time_ns() // 1_000_000
        steps = [None] * count
        steps[0] = dict(state="in_progress", evidence="", startedAt=now)
        record = cls(identity, uuid.uuid4().hex, 0,
                     dict(issue=issue, verb=verb, startedAt=now, steps=steps),
                     dict(schema=schema, issue=issue, gates=[], reviews=[], steps={}))
        record.commit()
        return record

    @classmethod
    def read(cls, repo, num, run, revision=None):
        identity = key(repo, num)
        if not re.fullmatch("[0-9a-f]{32}", run):
            raise RuntimeError("invalid run ID")
        with closing(database()) as db:
            row = db.execute("""SELECT revision, body FROM snapshots
                WHERE repo=? AND issue=? AND run=? AND (? IS NULL OR revision=?)
                ORDER BY revision DESC LIMIT 1""", (*identity, run, revision, revision)).fetchone()
        if row is None:
            raise RuntimeError("no such run or revision for this issue")
        body = json.loads(row[1])
        issue = f"{identity[0]}#{num}"
        if (body.get("run") != run or body.get("revision") != row[0] or
                body["state"]["issue"] != issue or body["evidence"]["issue"] != issue):
            raise RuntimeError("issue snapshot identity mismatch")
        return cls(identity, run, row[0], body["state"], body["evidence"])

    def snapshot(self):
        return dict(run=self.run, revision=self.revision, state=self.state, evidence=self.evidence)

    def commit(self):
        """Two writers from revision N compete for the same unique N+1. Never silently retry a side effect."""
        self.revision += 1
        self.state["updatedAt"] = time.time_ns() // 1_000_000
        body = json.dumps(self.snapshot(), ensure_ascii=False)
        try:
            with closing(database()) as db, db:
                db.execute("INSERT INTO snapshots VALUES (?, ?, ?, ?, ?, ?)",
                           (*self.identity, self.run, self.revision, self.state["updatedAt"], body))
        except sqlite3.IntegrityError as e:
            raise RuntimeError("concurrent update: run-show and reconcile before retrying") from e
        return f"run {self.run} revision {self.revision}"
