"""Git-backed SQLite checkpoint store for a trusted controller.

Use a dedicated PRIVATE state repository for nonpublic data. This adapter never
pushes to a source branch. Only a pre-created, append-only state branch may be
used; protect it against deletion/force-push. No agent receives these credentials.
A failed/ambiguous push must be reconciled by fetching again before acting.
"""
from __future__ import annotations
import os
import re
import sqlite3
import subprocess
import tempfile
from pathlib import Path

class StateError(RuntimeError):
    pass

class GitState:
    def __init__(self, repo: Path, branch: str = "state/yorpdev"):
        if not re.fullmatch(r"state/[a-z0-9][a-z0-9-]{0,63}", branch):
            raise StateError("Dedicated state branch required")
        self.repo = repo.resolve()
        self.ref = "refs/heads/" + branch

    def _git(self, *args: str, data: bytes | None = None, env=None) -> bytes:
        try:
            result = subprocess.run(["git", "-C", str(self.repo), *args],
                input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                timeout=60, check=True, env=env)
        except (OSError, subprocess.SubprocessError) as exc:
            raise StateError("Git state operation failed; reconcile remote before retry") from exc
        return result.stdout

    def head(self) -> str:
        self._git("fetch","--no-tags","origin",self.ref)
        sha = self._git("rev-parse","FETCH_HEAD").decode().strip()
        if not re.fullmatch(r"[0-9a-f]{40}",sha):
            raise StateError("Invalid state commit")
        return sha

    def restore(self, path: Path) -> str:
        if path.exists():
            raise StateError("Restore requires a fresh path")
        head = self.head()
        listing = self._git("ls-tree","--name-only",head).decode().splitlines()
        if "ledger.sqlite" not in listing:
            raise StateError("State branch is not initialized")
        size = int(self._git("cat-file","-s",head+":ledger.sqlite"))
        if not 0 < size <= 8_000_000:
            raise StateError("Invalid checkpoint size")
        data = self._git("show",head+":ledger.sqlite")
        try:
            with path.open("xb") as handle:
                handle.write(data)
            with sqlite3.connect(path) as db:
                if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise StateError("Checkpoint integrity failure")
        except (OSError,sqlite3.Error,StateError):
            path.unlink(missing_ok=True)
            raise
        return head

    def save(self, path: Path, expected: str, *, initialize: bool = False) -> str:
        if not path.is_file() or not re.fullmatch(r"[0-9a-f]{40}",expected):
            raise StateError("Valid database and expected state commit required")
        if self.head() != expected:
            raise StateError("Stale checkpoint; restore and reconcile")
        listing = self._git("ls-tree","--name-only",expected).decode().splitlines()
        if ("ledger.sqlite" in listing) == initialize:
            raise StateError("Initialization mismatch")
        with tempfile.TemporaryDirectory() as directory:
            scratch=Path(directory)
            checkpoint=scratch/"snapshot.sqlite"
            with sqlite3.connect(path) as source, sqlite3.connect(checkpoint) as target:
                source.backup(target)
                if target.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise StateError("Checkpoint integrity failure")
            if checkpoint.stat().st_size > 8_000_000:
                raise StateError("Checkpoint too large; archive required")
            blob=self._git("hash-object","-w",str(checkpoint)).decode().strip()
            env={**os.environ,"GIT_INDEX_FILE":str(scratch/"index")}
            self._git("read-tree",expected,env=env)
            self._git("update-index","--add","--cacheinfo",f"100644,{blob},ledger.sqlite",env=env)
            tree=self._git("write-tree",env=env).decode().strip()
            commit=self._git("-c","user.name=YorpDev State","-c","user.email=yorpdev-state@users.noreply.github.com",
                             "commit-tree",tree,"-p",expected,"-m","Checkpoint execution ledger").decode().strip()
            # Non-force push rejects concurrent children of the same parent.
            self._git("push","origin",commit+":"+self.ref)
            if self.head()!=commit:
                raise StateError("Checkpoint acknowledgment ambiguous; reconcile")
            return commit
