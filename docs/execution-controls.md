# Execution controls and qualification

This increment is an offline control-plane implementation, not a live autonomous worker.

- SQLite transactions serialize claims and conserve reserved wall time even after interruption.
- Default stop is engaged. Expired leases become interrupted, not automatically reusable; a trusted controller must confirm worker termination before settlement.
- UTC daily run count and monthly reserved seconds are enforced. Default maximum is 74,400 seconds (1,240 minutes) per UTC month, an internal ceiling rather than a billing guarantee.
- No provider calls, scheduler, Git credentials, subprocesses or production access are enabled.
- SQLite survives process restarts on the same durable filesystem. GitHub-hosted runners are ephemeral; durable remote backing, authenticated single-writer access and atomic reconciliation across jobs remain required. Do not put the ledger in a public branch or cache.
- Ledger timestamps, termination evidence and stop controls are trusted-controller inputs; agent access to the database is prohibited. The ledger does not kill a process or establish independent evidence by itself.
- Prompt and Aider argument generation are preparations only; edit scope requires filesystem-level enforcement, isolated tests and review. CLI arguments alone are not a sandbox.
- OpenRouter catalog checks require an exact :free model and all known prices zero. This is not account or live provider qualification; require a free-only egress gateway, account settings, live pricing and request ceilings before activation.
- Cloudflare Workers AI Free documentation: https://developers.cloudflare.com/workers-ai/platform/pricing/ ; 10,000 neurons/day, paid plans can charge overage. Verify the actual Workers subscription and model availability before calls.
- GitHub Actions: https://docs.github.com/en/actions/concepts/billing-and-usage ; standard public runners are free. Verify account spending controls before private repository workloads.
- Aider scripting: https://aider.chat/docs/scripting.html ; pin version/dependencies and qualify actual invocation in a disposable synthetic repo before enabling model credentials.
- OpenRouter pricing: https://openrouter.ai/pricing ; free-tier requests limited and model availability variable. Do not transmit nonpublic code until terms and explicit authorization are established.

## Outstanding activation gates

1. Durable cloud ledger and controller authentication, recovery across runner replacement.
2. Verify actual account billing controls, exact eligible model, source-sharing policy and scoped credentials.
3. Pin and install Aider, run isolated synthetic live qualification with controlled egress and request accounting.
4. Implement process termination on emergency stop and timeout, immutable test harness, bounded repair flow and review.
5. Run independent acceptance tests and draft PR integration with least privilege.
6. Owner approval before recurring execution; production deployment remains prohibited.
