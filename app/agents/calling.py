"""Calling agent: IVR menu, key-press handling, retries, safety & opt-out guards."""

from app.db.postgres import log_call_response
from app.rules import MENU_PROMPT, check_opt_out, check_safety, parse_menu_input
from app.state import AgentState


def calling_node(state: AgentState) -> AgentState:
    user_input = state.get("user_input", "")
    visit_id = state.get("visit_id")
    customer_id = state["customer_id"]
    attempt_no = state.get("attempt_no", 0) + 1
    wrong_key_retries = state.get("wrong_key_retries", 0)
    no_answer_retries = state.get("no_answer_retries", 0)
    appliance = state.get("appliance", "appliance")
    booked_slot = state.get("booked_slot", "")

    messages = list(state.get("messages", []))
    messages.append({"role": "customer", "text": user_input})

    # 1. Safety check ALWAYS runs first
    if check_safety(user_input):
        log_call_response(visit_id, customer_id, attempt_no, user_input, None, "safety_urgent")
        reply = (
            "Please switch off and unplug the appliance immediately if it is safe to do so. "
            "I am marking this as urgent and connecting you to a human agent right away."
        )
        messages.append({"role": "agent", "text": reply})
        return {
            **state,
            "attempt_no": attempt_no,
            "safety_triggered": True,
            "needs_human": True,
            "human_reason": "Safety hazard reported (burning/smoke/spark/shock).",
            "decision_action": "human_handoff_urgent",
            "bot_reply": reply,
            "messages": messages,
            "next_step": "decision",
        }

    # 2. Opt-out check ALWAYS runs second
    if check_opt_out(user_input):
        log_call_response(visit_id, customer_id, attempt_no, user_input, None, "opt_out")
        reply = (
            "I sincerely apologise for the disturbance. I have marked your number as Do-Not-Call, "
            "stopped all retries and future calls, and flagged a human to check your booking."
        )
        messages.append({"role": "agent", "text": reply})
        return {
            **state,
            "attempt_no": attempt_no,
            "opt_out_triggered": True,
            "needs_human": True,
            "human_reason": "Customer requested do_not_call.",
            "decision_action": "opt_out_do_not_call",
            "bot_reply": reply,
            "messages": messages,
            "next_step": "decision",
        }

    # 3. Parse IVR key press / no answer / free text
    parsed = parse_menu_input(user_input)

    if parsed == "1":
        log_call_response(visit_id, customer_id, attempt_no, user_input, "1", "confirmed_key")
        reply = (
            f"Thank you! Your {appliance} visit tomorrow ({booked_slot}) is confirmed. "
            "If you have any changes or questions, just let me know."
        )
        messages.append({"role": "agent", "text": reply})
        return {
            **state,
            "attempt_no": attempt_no,
            "menu_choice": "1",
            "was_confirmed": True,
            "decision_action": "confirm_visit",
            "bot_reply": reply,
            "messages": messages,
            "next_step": "decision",
        }

    if parsed == "2":
        log_call_response(visit_id, customer_id, attempt_no, user_input, "2", "cancelled_key")
        reply = f"Got it. I have noted your request to cancel tomorrow's {appliance} visit ({booked_slot})."
        messages.append({"role": "agent", "text": reply})
        return {
            **state,
            "attempt_no": attempt_no,
            "menu_choice": "2",
            "was_confirmed": False,
            "decision_action": "cancel_visit",
            "bot_reply": reply,
            "messages": messages,
            "next_step": "decision",
        }

    if parsed == "3":
        log_call_response(visit_id, customer_id, attempt_no, user_input, "3", "reschedule_key")
        reply = (
            f"Sure, let's reschedule your {appliance} visit. "
            "Which slot works for you tomorrow (09-11, 11-13, 14-16, or 16-18)?"
        )
        messages.append({"role": "agent", "text": reply})
        return {
            **state,
            "attempt_no": attempt_no,
            "menu_choice": "3",
            "bot_reply": reply,
            "messages": messages,
            "next_step": "end",
        }

    if parsed == "wrong_key":
        wrong_key_retries += 1
        key = user_input.strip()
        log_call_response(visit_id, customer_id, attempt_no, user_input, key, "wrong_key")
        if wrong_key_retries > 2:
            reply = "I didn't receive a valid key after 2 retries. Connecting you to a human agent."
            messages.append({"role": "agent", "text": reply})
            return {
                **state,
                "attempt_no": attempt_no,
                "wrong_key_retries": wrong_key_retries,
                "menu_choice": "wrong_key",
                "needs_human": True,
                "human_reason": "Exceeded 2 wrong-key retries.",
                "decision_action": "human_handoff",
                "bot_reply": reply,
                "messages": messages,
                "next_step": "decision",
            }
        reply = f"Invalid key '{key}'. {MENU_PROMPT}"
        messages.append({"role": "agent", "text": reply})
        return {
            **state,
            "attempt_no": attempt_no,
            "wrong_key_retries": wrong_key_retries,
            "menu_choice": "wrong_key",
            "bot_reply": reply,
            "messages": messages,
            "next_step": "end",
        }

    if parsed == "no_answer":
        no_answer_retries += 1
        log_call_response(visit_id, customer_id, attempt_no, user_input, None, "no_answer")
        if no_answer_retries > 1:
            reply = (
                "No answer after retry. Keeping your slot as-is until a human agent follows up."
            )
            messages.append({"role": "agent", "text": reply})
            return {
                **state,
                "attempt_no": attempt_no,
                "no_answer_retries": no_answer_retries,
                "menu_choice": "no_answer",
                "needs_human": True,
                "human_reason": "No answer after 1 retry; slot kept until human decides.",
                "decision_action": "no_answer_keep_slot",
                "bot_reply": reply,
                "messages": messages,
                "next_step": "decision",
            }
        reply = f"No answer detected. Retrying call once: {MENU_PROMPT}"
        messages.append({"role": "agent", "text": reply})
        return {
            **state,
            "attempt_no": attempt_no,
            "no_answer_retries": no_answer_retries,
            "menu_choice": "no_answer",
            "bot_reply": reply,
            "messages": messages,
            "next_step": "end",
        }

    # 4. Free text -> pass to Detail agent (LLM + RAG)
    log_call_response(visit_id, customer_id, attempt_no, user_input, None, "free_text")
    return {
        **state,
        "attempt_no": attempt_no,
        "menu_choice": "free_text",
        "messages": messages,
        "next_step": "detail",
    }
