"""Prepare a bounded Aider invocation without executing it.

Aider must eventually run in a disposable sandbox against a trusted free-only
egress proxy. This module intentionally cannot launch processes or make calls.
"""
from pathlib import PurePosixPath
import re

def command(model: str, files: list[str]) -> tuple[str,...]:
    if not isinstance(model,str) or not re.fullmatch(r"[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+:free",model):
        raise ValueError("Exact qualified free model required")
    if not files or len(files)>30:
        raise ValueError("Explicit editable files required")
    for name in files:
        if (not isinstance(name,str) or not re.fullmatch(r"[A-Za-z0-9_./-]{1,200}",name)
            or name.startswith("-") or any(p in ("",".","..") or p.startswith(".") for p in name.split("/"))
            or PurePosixPath(name).parts[0] in {"tests","yorpdev","docs","policy.json","queue.json"}):
            raise ValueError("Unsafe editable path")
    return ("aider","--model","openrouter/"+model,"--message-file","/control/prompt.txt",
            "--yes-always","--no-auto-commits","--no-auto-test","--no-auto-lint",
            "--no-suggest-shell-commands","--no-stream","--no-analytics","--map-tokens","0",
            "--",*files)
