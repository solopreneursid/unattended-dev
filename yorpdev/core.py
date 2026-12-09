"""Strict, read-only policy and queue evaluation. No provider calls."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

class ValidationError(ValueError):
    """Invalid or unsafe configuration."""

def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValidationError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result

def load_json(path: Path) -> dict[str, Any]:
    try:
        if path.stat().st_size > 1_000_000:
            raise ValidationError("Configuration exceeds 1 MB")
        data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_object)
    except (OSError, UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ValidationError(f"Cannot read {path.name}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValidationError(f"{path.name} must contain an object")
    return data

def _keys(obj: Any, expected: set[str], label: str) -> None:
    if not isinstance(obj, dict) or set(obj) != expected:
        raise ValidationError(f"{label}: invalid or missing fields")

def _exact(value: Any, expected: Any, label: str) -> None:
    if type(value) is not type(expected) or value != expected:
        raise ValidationError(f"{label}: must be {expected!r}")

def validate_policy(policy: dict[str, Any]) -> None:
    false_fields = {"paid_ai_models", "automatic_credit_purchases",
                    "automatic_plan_upgrades", "local_computer_required", "dedicated_servers"}
    _keys(policy, false_fields | {"schema_version", "additional_monthly_budget",
                                  "execution", "security"}, "policy")
    _exact(policy["schema_version"], 1, "schema_version")
    _exact(policy["additional_monthly_budget"], 0, "budget")
    for key in false_fields:
        _exact(policy[key], False, key)
    execution = policy["execution"]
    caps = {"concurrent_workers": 1, "max_daily_runs": 2,
            "max_minutes_per_run": 20, "max_repair_attempts": 3}
    _keys(execution, set(caps) | {"enabled", "preserve_progress",
                                 "resume_after_quota_reset"}, "execution")
    _exact(execution["enabled"], False, "execution.enabled")
    for key, maximum in caps.items():
        value = execution[key]
        if type(value) is not int or not 1 <= value <= maximum:
            raise ValidationError(f"execution.{key}: outside allowed bounds")
    for key in ("preserve_progress", "resume_after_quota_reset"):
        _exact(execution[key], True, key)
    security = policy["security"]
    security_fields = {"production_secrets_access", "unapproved_external_code_sharing",
                       "automatic_production_deployment", "automatic_paid_fallback"}
    _keys(security, security_fields, "security")
    for key in security_fields:
        _exact(security[key], False, key)

IDENTIFIER = re.compile(r"[a-z][a-z0-9-]{0,63}\Z")
STATUSES = {"pending", "blocked", "completed"}
TASK_FIELDS = {"id", "project", "priority", "title", "status", "depends_on",
               "evidence", "blocker"}

def _identifier(value: Any) -> bool:
    return isinstance(value, str) and IDENTIFIER.fullmatch(value) is not None

def _string_list(value: Any) -> bool:
    return isinstance(value, list) and all(isinstance(x, str) and x.strip() for x in value)

def validate_queue(queue: dict[str, Any]) -> dict[str, dict[str, Any]]:
    _keys(queue, {"schema_version", "tasks"}, "queue")
    _exact(queue["schema_version"], 1, "queue.schema_version")
    tasks = queue["tasks"]
    if not isinstance(tasks, list) or len(tasks) > 1000:
        raise ValidationError("tasks must be an array of at most 1000 items")
    index: dict[str, dict[str, Any]] = {}
    for task in tasks:
        _keys(task, TASK_FIELDS, "task")
        task_id = task["id"]
        if not _identifier(task_id) or not _identifier(task["project"]) or task_id in index:
            raise ValidationError("Invalid or duplicate task/project identifier")
        if type(task["priority"]) is not int or not 0 <= task["priority"] <= 3:
            raise ValidationError(f"{task_id}: invalid priority")
        if not isinstance(task["title"], str) or not task["title"].strip():
            raise ValidationError(f"{task_id}: missing title")
        if not isinstance(task["status"], str) or task["status"] not in STATUSES:
            raise ValidationError(f"{task_id}: invalid status")
        deps = task["depends_on"]
        if not _string_list(deps) or len(set(deps)) != len(deps) or task_id in deps:
            raise ValidationError(f"{task_id}: invalid dependencies")
        if not _string_list(task["evidence"]) or not isinstance(task["blocker"], str):
            raise ValidationError(f"{task_id}: invalid evidence or blocker")
        if task["status"] == "blocked" and not task["blocker"].strip():
            raise ValidationError(f"{task_id}: blocker explanation required")
        if task["status"] != "blocked" and task["blocker"]:
            raise ValidationError(f"{task_id}: unexpected blocker")
        if task["status"] == "completed" and not task["evidence"]:
            raise ValidationError(f"{task_id}: completion evidence required")
        index[task_id] = task

    for task_id, task in index.items():
        for dependency in task["depends_on"]:
            if dependency not in index:
                raise ValidationError(f"{task_id}: unknown dependency {dependency}")
            if task["status"] == "completed" and index[dependency]["status"] != "completed":
                raise ValidationError(f"{task_id}: incomplete dependency")
    # Kahn's algorithm avoids recursive stack limits on long dependency chains.
    counts = {key: len(task["depends_on"]) for key, task in index.items()}
    children: dict[str, list[str]] = {key: [] for key in index}
    for key, task in index.items():
        for dependency in task["depends_on"]:
            children[dependency].append(key)
    ready = [key for key, count in counts.items() if count == 0]
    visited = 0
    while ready:
        key = ready.pop()
        visited += 1
        for child in children[key]:
            counts[child] -= 1
            if counts[child] == 0:
                ready.append(child)
    if visited != len(index):
        raise ValidationError("Dependency cycle")
    return index

def evaluate(policy: dict[str, Any], queue: dict[str, Any]) -> dict[str, Any]:
    validate_policy(policy)
    index = validate_queue(queue)
    eligible = sorted(
        (task for task in index.values() if task["status"] == "pending" and
         all(index[dep]["status"] == "completed" for dep in task["depends_on"])),
        key=lambda task: (task["priority"], task["project"], task["id"]),
    )
    counts = {status: sum(task["status"] == status for task in index.values())
              for status in sorted(STATUSES)}
    return {"execution_enabled": False, "counts": counts,
            "eligible_count": len(eligible), "next_task": eligible[0] if eligible else None}
