# YorpDev

A cloud-run, zero-additional-expenditure development orchestrator. This repository is independent of the repositories it may eventually manage.

## Foundation (phase 1)

Python 3.11+ standard library only. No dependency installation, external AI calls, credentials, paid services, production deployments, or persistent servers. The foundation provides strict policy validation, a durable Git-versioned task queue, deterministic selection, and an explicit execution lock.

```sh
python3 -m yorpdev validate
python3 -m yorpdev next
python3 -m yorpdev status
python3 -m unittest discover -s tests -v
```

Queue changes are reviewed through Git commits. The CLI is deliberately read-only: task state and evidence are changed by a reviewed edit to queue.json, not by a running agent. No tasks are claimed or executed yet. The JSON printed by next is a proposed task, not an execution or authorization.

## Cost and security

The checked-in policy sets conservative ceilings and locks execution. It does not prove external billing controls. Before execution can be implemented or activated, confirm GitHub billing limits, exact eligible AI provider/model and free-plan behavior, external source-sharing authorization, credential isolation, persistent quota accounting, and a bounded isolated execution environment. Standard GitHub-hosted Linux CI is intended only for this public repository; confirm account/repository eligibility and spending controls before changing visibility or enabling recurring workflows.

Do not commit tokens, private repository URLs, proprietary source, production secrets or customer data here. No target repositories are registered. Do not enable paid fallback, automatic production deployments, or arbitrary command execution. Production promotion is a separate owner-controlled decision.

See [roadmap](docs/roadmap.md). The default CI is limited to validation/tests and does not run agents.
