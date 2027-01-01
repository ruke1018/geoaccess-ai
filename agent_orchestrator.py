"""Guardrailed project agent MVP: plan -> execute allowlisted checks -> report.

Usage: python agent_orchestrator.py --goal "Improve GeoAccess test coverage"
No remote code execution or LLM API is enabled in this initial version.
"""
from __future__ import annotations
import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CHECKS = {
    "unit_tests": [sys.executable, "-m", "pytest", "-q"],
    "syntax_check": [sys.executable, "-m", "compileall", "-q", "src", "api", "agent_orchestrator.py"],
}
def plan(goal: str) -> dict:
    if not goal.strip():
        raise ValueError("Goal must not be empty")
    return {"goal": goal.strip(), "steps": [
        {"agent": "planner", "task": "Define goal and acceptance criteria", "status": "completed"},
        {"agent": "developer", "task": "Inspect existing implementation; propose changes via PR", "status": "manual_review_required"},
        {"agent": "validator", "task": "Run allowlisted repository checks", "status": "pending"},
        {"agent": "reporter", "task": "Record evidence and remaining work", "status": "pending"},
    ], "acceptance_criteria": ["unit_tests pass", "syntax_check passes", "human reviews code changes"]}
def run_check(name: str, timeout: int = 180) -> dict:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT / "src")
    try:
        result = subprocess.run(CHECKS[name], cwd=ROOT, env=env, text=True,
                                capture_output=True, timeout=timeout, check=False)
        return {"check": name, "status": "passed" if result.returncode == 0 else "failed",
                "exit_code": result.returncode, "output": (result.stdout + "\n" + result.stderr)[-6000:]}
    except subprocess.TimeoutExpired:
        return {"check": name, "status": "timeout", "exit_code": None, "output": "Timed out"}
def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--goal", required=True)
    parser.add_argument("--report", default="agent_report.json")
    args = parser.parse_args()
    target = (ROOT / args.report).resolve()
    if ROOT not in target.parents:
        parser.error("Report must be written inside the repository")
    result = {"created_at": datetime.now(timezone.utc).isoformat(), "plan": plan(args.goal),
              "checks": [run_check(name) for name in CHECKS]}
    result["status"] = "checks_passed_review_required" if all(c["status"] == "passed" for c in result["checks"]) else "checks_failed"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"status": result["status"], "report": str(target)}, ensure_ascii=False))
    return 0 if result["status"] == "checks_passed_review_required" else 1
if __name__ == "__main__":
    raise SystemExit(main())
