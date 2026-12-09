import tempfile
import unittest
from pathlib import Path
from yorpdev.ledger import Ledger,Denied
from yorpdev.pipeline import Check,run_cycle

class SyntheticWorker:
    def __init__(self,success_at=2,review_pass=True,termination=True):
        self.edits=0
        self.success_at=success_at
        self.review_pass=review_pass
        self.termination=termination
        self.prompts=[]
    def edit(self,prompt):
        self.edits+=1
        self.prompts.append(prompt)
    def test(self):
        return Check(self.edits>=self.success_at,"Synthetic test evidence")
    def review(self):
        return Check(self.review_pass,"Synthetic review evidence")
    def terminate(self):
        return "Synthetic worker stopped" if self.termination else ""

class PipelineTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ledger=Ledger(Path(tmp.name)/"ledger.sqlite")
        self.ledger.set_stop(False,100,"Synthetic test")
        self.run_id=self.ledger.claim("task","request",101)
    def cycle(self,worker):
        return run_cycle(self.ledger,self.run_id,worker,{"title":"Correct fixture"},
                         base_sha="a"*40,allowed_files=["src/calc.py"],
                         acceptance=["Independent tests pass"],clock=lambda:102)
    def test_repair_and_review(self):
        worker=SyntheticWorker()
        self.assertEqual(self.cycle(worker),"passed")
        self.assertEqual(worker.edits,2)
        self.assertIn("Synthetic test evidence",worker.prompts[1])
        self.assertEqual(self.ledger.snapshot()["runs"][0]["repairs"],1)
    def test_repair_bound(self):
        worker=SyntheticWorker(success_at=99)
        self.assertEqual(self.cycle(worker),"failed")
        self.assertEqual(worker.edits,4)
    def test_review_rejection(self):
        worker=SyntheticWorker(success_at=1,review_pass=False)
        self.assertEqual(self.cycle(worker),"failed")
        self.assertEqual(worker.edits,4)
    def test_unconfirmed_termination(self):
        with self.assertRaises(RuntimeError):
            self.cycle(SyntheticWorker(termination=False))
        with self.assertRaises(Denied):
            self.ledger.claim("other","new",103)
