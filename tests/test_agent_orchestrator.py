from agent_orchestrator import CHECKS, plan

def test_plan_requires_goal():
    try:
        plan(" ")
    except ValueError:
        pass
    else:
        raise AssertionError("blank goal must be rejected")

def test_plan_has_review_gate():
    result = plan("Improve accessibility model")
    assert any(step["status"] == "manual_review_required" for step in result["steps"])

def test_checks_are_allowlisted():
    assert set(CHECKS) == {"unit_tests", "syntax_check"}
