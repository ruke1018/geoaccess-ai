# AI project development agent — MVP 1

## Current implementation
This is a **deterministic orchestration skeleton**, not yet an autonomous LLM coding agent.
It converts a goal into a structured plan, runs allowlisted tests and syntax checks, and writes an evidence report.
It does not yet generate code, fix failures, push commits, or deploy automatically.

## Run
```bash
pip install -r requirements.txt
python agent_orchestrator.py --goal "Improve GeoAccess spatial accessibility analysis" --report agent_report.json
```

## Next milestones
1. Add a provider-independent LLM planning adapter with schema validation.
2. Add a coding worker that only modifies a temporary working branch.
3. Implement bounded test-repair loop (maximum 3 attempts).
4. Open a draft pull request with test logs and diff.
5. Require human approval before merge/deploy and enforce budgets.

## Security
No arbitrary shell commands from model output; no secrets in reports; only allowlisted checks.
`agent_report.json` is a generated local artifact.
