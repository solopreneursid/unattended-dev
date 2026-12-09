"""Bounded offline repair/review orchestration.

The worker is injected by the trusted controller. No real inference adapter or
shell is wired here. Worker implementations must isolate generated code and
return independently verified evidence; never trust model-reported test results.
"""
from dataclasses import dataclass
from typing import Callable, Protocol
from .ledger import Ledger, Denied
from .prompt import build_prompt

@dataclass(frozen=True)
class Check:
    passed: bool
    evidence: str

class Worker(Protocol):
    def edit(self,prompt: str) -> None: ...
    def test(self) -> Check: ...
    def review(self) -> Check: ...
    def terminate(self) -> str: ...

def run_cycle(ledger: Ledger, run_id: str, worker: Worker, task: dict, *,
              base_sha: str, allowed_files: list[str], acceptance: list[str],
              clock: Callable[[],int]) -> str:
    """No PR publishing; passed means test and review acceptance only."""
    failure=""
    outcome="failed"
    evidence=""
    try:
        while True:
            ledger.authorize_step(run_id,clock())
            worker.edit(build_prompt(task,base_sha=base_sha,allowed_files=allowed_files,
                                     acceptance=acceptance,failure=failure))
            ledger.authorize_step(run_id,clock())
            test=worker.test()
            if not isinstance(test,Check) or type(test.passed) is not bool or not test.evidence:
                raise ValueError("Independent test evidence required")
            if test.passed:
                ledger.authorize_step(run_id,clock())
                review=worker.review()
                if not isinstance(review,Check) or type(review.passed) is not bool or not review.evidence:
                    raise ValueError("Independent review evidence required")
                if review.passed:
                    outcome="passed"
                    evidence=test.evidence+"; "+review.evidence
                    break
                failure=review.evidence[:4000]
            else:
                failure=test.evidence[:4000]
            ledger.reserve_repair(run_id,clock())
    except Denied:
        evidence="Control denied further work"
    except Exception:
        evidence="Worker or validation failure"
    # If termination cannot be confirmed, do not settle or release the lease.
    termination=worker.terminate()
    if not isinstance(termination,str) or not termination.strip():
        raise RuntimeError("Worker termination unconfirmed; reconcile lease")
    if outcome=="passed":
        try:
            ledger.settle(run_id,clock(),"passed",evidence+"; "+termination)
            return "passed"
        except Denied:
            outcome="cancelled"
            evidence="Stop or lease expiry before acceptance"
    ledger.settle(run_id,clock(),outcome,evidence+"; "+termination)
    return outcome
