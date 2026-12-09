import tempfile
import unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

from yorpdev.ledger import Ledger, Denied
from yorpdev.prompt import build_prompt
from yorpdev.qualification import qualify_free_model
from yorpdev.aider_adapter import command

NOW=1796774400

class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"ledger.sqlite"
        self.ledger=Ledger(self.path,run_seconds=60,monthly_seconds=120)
        self.ledger.set_stop(False,NOW,"Synthetic test only")

    def test_restart_and_duplicate(self):
        run=self.ledger.claim("task","request",NOW)
        new=Ledger(self.path,run_seconds=60,monthly_seconds=120)
        self.assertEqual(new.snapshot()["runs"][0]["id"],run)
        with self.assertRaises(Denied):
            new.claim("task","request",NOW+1)
        new.settle(run,NOW+2,"passed","synthetic test passed")
        with self.assertRaises(Denied):
            new.claim("task","new-request",NOW+3)

    def test_stop_and_repair_cap(self):
        run=self.ledger.claim("task","request",NOW)
        for _ in range(3):
            self.ledger.reserve_repair(run,NOW+1)
        with self.assertRaises(Denied):
            self.ledger.reserve_repair(run,NOW+1)
        self.ledger.set_stop(True,NOW+2,"Owner stop")
        with self.assertRaises(Denied):
            self.ledger.authorize_step(run,NOW+3)
        with self.assertRaises(Denied):
            self.ledger.settle(run,NOW+3,"passed","test")
        self.ledger.settle(run,NOW+3,"cancelled","worker terminated")

    def test_interrupted_recovery_blocks_overlap(self):
        run=self.ledger.claim("task","request",NOW)
        self.assertEqual(self.ledger.recover(NOW+60),[run])
        self.assertEqual(self.ledger.recover(NOW+61),[])
        with self.assertRaises(Denied):
            self.ledger.claim("other","second",NOW+61)
        self.ledger.settle(run,NOW+62,"failed","confirmed process gone")
        self.ledger.claim("task","second",NOW+63)

    def test_daily_and_monthly_caps(self):
        for n in range(2):
            run=self.ledger.claim("task",str(n),NOW+n*2)
            self.ledger.settle(run,NOW+n*2+1,"failed","test failure")
        with self.assertRaises(Denied):
            self.ledger.claim("task","third",NOW+5)
        with self.assertRaises(Denied):
            self.ledger.claim("task","third",NOW+86400)

    def test_concurrent_claims(self):
        def claim(n):
            try:
                return self.ledger.claim("task",str(n),NOW)
            except Denied:
                return None
        with ThreadPoolExecutor(max_workers=8) as pool:
            results=list(pool.map(claim,range(8)))
        self.assertEqual(sum(x is not None for x in results),1)

    def test_default_stopped_and_boundary(self):
        fresh=Ledger(Path(self.tmp.name)/"fresh.sqlite")
        with self.assertRaises(Denied):
            fresh.claim("task","request",NOW)
        before_midnight=NOW-(NOW%86400)+86399
        run=self.ledger.claim("task","request",before_midnight)
        self.assertEqual(self.ledger.snapshot()["runs"][0]["seconds_reserved"],1)
        with self.assertRaises(Denied):
            self.ledger.authorize_step(run,before_midnight+1)

class AdapterTests(unittest.TestCase):
    def test_prompt_scope_and_determinism(self):
        args=dict(base_sha="a"*40,allowed_files=["src/main.py"],acceptance=["Existing tests pass"])
        self.assertEqual(build_prompt({"title":"Fix calculation"},**args),
                         build_prompt({"title":"Fix calculation"},**args))
        for path in ("../escape",".github/workflows/x","tests/test_x.py","policy.json"):
            with self.assertRaises(ValueError):
                build_prompt({"title":"Fix"},**{**args,"allowed_files":[path]})

    def test_exact_free_model_pricing(self):
        model="example/model:free"
        entry={"id":model,"pricing":{"prompt":"0","completion":"0","request":"0"}}
        self.assertEqual(qualify_free_model(entry,model),model)
        for bad in ("0.001","NaN",None,True):
            with self.assertRaises(ValueError):
                qualify_free_model({**entry,"pricing":{**entry["pricing"],"request":bad}},model)
        with self.assertRaises(ValueError):
            qualify_free_model(entry,"openrouter/free")

    def test_adapter_is_plan_only(self):
        args=command("example/model:free",["src/main.py"])
        self.assertIn("--no-auto-commits",args)
        self.assertEqual(args[-1],"src/main.py")
        for path in ("-evil","../escape",".env","tests/test_x.py"):
            with self.assertRaises(ValueError):
                command("example/model:free",[path])
