import copy
import json
import tempfile
import unittest
from pathlib import Path

from yorpdev.core import ValidationError, evaluate, load_json, validate_policy, validate_queue

ROOT = Path(__file__).resolve().parents[1]

class FoundationTests(unittest.TestCase):
    def setUp(self):
        self.policy = load_json(ROOT / "policy.json")
        self.queue = load_json(ROOT / "queue.json")

    def test_initial_selection(self):
        result = evaluate(self.policy, self.queue)
        self.assertFalse(result["execution_enabled"])
        self.assertEqual(result["next_task"]["id"], "queue-lifecycle")
        self.assertEqual(result["eligible_count"], 1)

    def test_cost_and_activation_fail_closed(self):
        for key, value in (("additional_monthly_budget", 1), ("paid_ai_models", True),
                           ("additional_monthly_budget", False)):
            policy = copy.deepcopy(self.policy)
            policy[key] = value
            with self.subTest(key=key, value=value), self.assertRaises(ValidationError):
                validate_policy(policy)
        self.policy["execution"]["enabled"] = True
        with self.assertRaises(ValidationError):
            validate_policy(self.policy)

    def test_limits_and_unknown_fields(self):
        self.policy["execution"]["max_daily_runs"] = 3
        with self.assertRaises(ValidationError):
            validate_policy(self.policy)
        self.policy["execution"]["max_daily_runs"] = 2
        self.policy["security"]["production_secrets_access"] = True
        with self.assertRaises(ValidationError):
            validate_policy(self.policy)
        self.policy["security"]["production_secrets_access"] = False
        self.policy["unexpected"] = False
        with self.assertRaises(ValidationError):
            validate_policy(self.policy)

    def test_dependency_cycle(self):
        self.queue["tasks"][1]["depends_on"] = ["agent-adapter"]
        with self.assertRaises(ValidationError):
            validate_queue(self.queue)

    def test_missing_dependency_and_duplicate(self):
        self.queue["tasks"][1]["depends_on"] = ["unknown"]
        with self.assertRaises(ValidationError):
            validate_queue(self.queue)
        self.queue["tasks"][1]["depends_on"] = []
        self.queue["tasks"].append(copy.deepcopy(self.queue["tasks"][1]))
        with self.assertRaises(ValidationError):
            validate_queue(self.queue)

    def test_completion_requires_evidence_and_dependencies(self):
        task = self.queue["tasks"][2]
        task["status"] = "completed"
        with self.assertRaises(ValidationError):
            validate_queue(self.queue)
        task["evidence"] = ["test evidence"]
        with self.assertRaises(ValidationError):
            validate_queue(self.queue)

    def test_blocker_requires_explanation(self):
        self.queue["tasks"][0]["blocker"] = ""
        with self.assertRaises(ValidationError):
            validate_queue(self.queue)

    def test_no_eligible_task(self):
        self.queue["tasks"][1]["status"] = "blocked"
        self.queue["tasks"][1]["blocker"] = "Awaiting review"
        self.assertIsNone(evaluate(self.policy, self.queue)["next_task"])

    def test_duplicate_json_keys_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "data.json"
            path.write_text('{"key": 1, "key": 2}', encoding="utf-8")
            with self.assertRaises(ValidationError):
                load_json(path)

if __name__ == "__main__":
    unittest.main()
