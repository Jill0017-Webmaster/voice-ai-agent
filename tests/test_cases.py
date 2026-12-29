"""Integration tests for all 8 assignment test cases."""

from scripts.run_cases import run_all_cases


def test_all_eight_cases_pass():
    results = run_all_cases()
    assert len(results) == 8
    failed = [r for r in results if not r["passed"]]
    assert not failed, f"Failed cases: {failed}"
