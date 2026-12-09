# YorpDev

A cloud-run, zero-additional-expenditure development orchestrator, independent of its eventual target repositories.

Python 3.11+ standard library and Git. No inference or scheduled execution enabled.

```sh
python3 -m yorpdev validate
python3 -m yorpdev next
python3 -m yorpdev status
python3 -m unittest discover -s tests -v
```

The read-only CLI proposes tasks from the Git-versioned queue. The execution-control library adds transactional claims, UTC run reservations, repair caps, interruption reconciliation, emergency stop, Git checkpoint persistence, deterministic prompts, exact free-model catalog validation, Aider argument preparation and a bounded synthetic worker cycle. No real coding worker is wired. Never use the public source repository for private execution records, proprietary code or tokens.

See [roadmap](docs/roadmap.md) and [execution controls](docs/execution-controls.md). Actual provider-side billing verification, a dedicated protected cloud state branch, independent sandbox qualification, credential isolation and production approval gates are mandatory. Default CI runs only tests with read-only repository permission.
