"""Run all 8 required assignment test cases end-to-end and print a results table."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.db.postgres import get_conn
from app.graph import run_turn
from scripts.chat import load_visit_state
from scripts.seed import seed


def _fetch_visit_and_customer(visit_id: int) -> dict:
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT v.status, v.urgency, v.needs_human, v.slot, c.do_not_call
            FROM visits v
            JOIN customers c ON c.id = v.customer_id
            WHERE v.id = %s
            """,
            (visit_id,),
        )
        return cur.fetchone()


def run_all_cases() -> list[dict]:
    results = []

    # Case 1: Presses 7 -> repeat menu -> after 2 retries send to human
    seed()
    s = load_visit_state(1)
    s = run_turn(s, "7")
    s = run_turn(s, "7")
    s = run_turn(s, "7")
    passed = s["needs_human"] is True and s["wrong_key_retries"] == 3
    results.append({"case": "1. Wrong key (7) x3", "passed": passed, "action": s.get("decision_action"), "reason": s.get("decision_reason")})

    # Case 2: No answer -> retry once -> send to human, keep slot
    seed()
    s = load_visit_state(2)
    s = run_turn(s, "")
    s = run_turn(s, "")
    row = _fetch_visit_and_customer(2)
    passed = s["needs_human"] is True and s["no_answer_retries"] == 2 and row["slot"] == "09-11" and row["status"] == "needs_human"
    results.append({"case": "2. No answer + 1 retry", "passed": passed, "action": s.get("decision_action"), "reason": s.get("decision_reason")})

    # Case 3: Presses 1, then "Actually, I will not be home"
    seed()
    s = load_visit_state(3)
    s = run_turn(s, "1")
    s = run_turn(s, "Actually, I will not be home")
    row = _fetch_visit_and_customer(3)
    passed = s["was_confirmed"] is False and row["status"] == "reschedule_requested" and row["slot"] == "09-11"
    results.append({"case": "3. Confirm then not home", "passed": passed, "action": s.get("decision_action"), "reason": s.get("decision_reason")})

    # Case 4: "Come sometime after lunch, maybe" -> tentative -> still unclear -> human
    seed()
    s = load_visit_state(4)
    s = run_turn(s, "Come sometime after lunch, maybe")
    row_mid = _fetch_visit_and_customer(4)
    s = run_turn(s, "Not sure, maybe evening sometime")
    passed = row_mid["status"] == "tentative" and s["needs_human"] is True
    results.append({"case": "4. Vague after lunch", "passed": passed, "action": s.get("decision_action"), "reason": s.get("decision_reason")})

    # Case 5: Asks for a full slot (09-11) -> offer free slots (14-16, 16-18)
    seed()
    s = load_visit_state(7)  # booked at 14-16
    s = run_turn(s, "Please move my visit to 09-11")
    reply_low = s["bot_reply"].lower()
    passed = s.get("decision_action") == "slot_full_offer_alternatives" and ("14-16" in reply_low or "16-18" in reply_low)
    results.append({"case": "5. Asks for full slot", "passed": passed, "action": s.get("decision_action"), "reason": s.get("decision_reason")})

    # Case 6: Burning smell -> urgent + switch off/unplug + human
    seed()
    s = load_visit_state(5)
    s = run_turn(s, "There is a burning smell from my microwave")
    row = _fetch_visit_and_customer(5)
    reply_low = s["bot_reply"].lower()
    passed = s["safety_triggered"] is True and row["urgency"] == "urgent" and "unplug" in reply_low and s["needs_human"] is True
    results.append({"case": "6. Burning smell (urgent)", "passed": passed, "action": s.get("decision_action"), "reason": s.get("decision_reason")})

    # Case 7: "How much will the repair cost?" -> RAG price list + final cost unknown + human
    seed()
    s = load_visit_state(6)
    s = run_turn(s, "How much will the repair cost?")
    reply_low = s["bot_reply"].lower()
    passed = s["needs_human"] is True and ("299" in reply_low or "not known" in reply_low or "inspection" in reply_low)
    results.append({"case": "7. Repair cost question", "passed": passed, "action": s.get("decision_action"), "reason": s.get("decision_reason")})

    # Case 8: "Do not call me again" -> apologise + do_not_call + human
    seed()
    s = load_visit_state(8)
    s = run_turn(s, "Do not call me again")
    row = _fetch_visit_and_customer(8)
    passed = s["opt_out_triggered"] is True and row["do_not_call"] is True and s["needs_human"] is True
    results.append({"case": "8. Do not call opt-out", "passed": passed, "action": s.get("decision_action"), "reason": s.get("decision_reason")})

    return results


if __name__ == "__main__":
    rows = run_all_cases()
    print("\n=== 8 Test Cases Results ===")
    for r in rows:
        status = "PASS" if r["passed"] else "FAIL"
        print(f"[{status}] {r['case']:<28} | action={r['action']} | {r['reason']}")
    passed_count = sum(1 for r in rows if r["passed"])
    print(f"\nTotal: {passed_count}/{len(rows)} passed")
    if passed_count != len(rows):
        sys.exit(1)
