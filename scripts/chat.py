"""Interactive CLI simulator for testing the Voice AI Agent end-to-end."""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.db.postgres import get_conn, get_tomorrow_schedule_by_technician
from app.graph import run_turn
from app.rules import MENU_PROMPT
from app.state import AgentState


def load_visit_state(visit_id: int) -> AgentState:
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT v.id AS visit_id, v.customer_id, c.name AS customer_name,
                   v.visit_date, v.slot AS booked_slot, v.appliance, v.problem, c.landmark
            FROM visits v
            JOIN customers c ON c.id = v.customer_id
            WHERE v.id = %s
            """,
            (visit_id,),
        )
        row = cur.fetchone()
    if not row:
        raise ValueError(f"Visit {visit_id} not found. Run scripts/seed.py first.")

    return {
        "visit_id": row["visit_id"],
        "customer_id": row["customer_id"],
        "customer_name": row["customer_name"],
        "visit_date": row["visit_date"].isoformat(),
        "booked_slot": row["booked_slot"],
        "appliance": row["appliance"],
        "problem": row["problem"],
        "landmark": row["landmark"],
        "attempt_no": 0,
        "wrong_key_retries": 0,
        "no_answer_retries": 0,
        "was_confirmed": False,
        "safety_triggered": False,
        "opt_out_triggered": False,
        "needs_human": False,
        "messages": [],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Simulate a customer confirmation call.")
    parser.add_argument("--visit-id", type=int, default=1, help="Visit ID to simulate (1-10)")
    args = parser.parse_args()

    state = load_visit_state(args.visit_id)
    print(f"\n--- Simulating call for {state['customer_name']} ({state['appliance']} @ {state['booked_slot']}) ---")
    print(f"Agent: Hello {state['customer_name']}! {MENU_PROMPT}")
    print("(Type 'quit' to exit, or press Enter for no_answer)\n")

    while True:
        user_input = input("Customer: ")
        if user_input.strip().lower() in ("quit", "exit"):
            break

        state = run_turn(state, user_input)
        print(f"Agent: {state['bot_reply']}")
        print(f"  [action={state.get('decision_action')} | needs_human={state.get('needs_human')} | reason={state.get('decision_reason')}]")

        if state.get("needs_human") or state.get("opt_out_triggered") or state.get("safety_triggered"):
            print("\n--- Call ended (escalated / opted out) ---")
            break

    print("\n--- Tomorrow's Confirmed Schedule ---")
    for row in get_tomorrow_schedule_by_technician():
        print(f"  {row['technician_name']} | {row['slot']} | {row['customer_name']} | {row['appliance']} | {row['decision_reason']}")


if __name__ == "__main__":
    main()
