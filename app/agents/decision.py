"""Decision agent: transactional schedule updates, waiting-list backfill, and human handoff."""

from datetime import date

from app.db.mongo import save_decision_log, save_transcript
from app.db.postgres import (
    confirm_or_reschedule_visit,
    get_conn,
    get_free_slots,
    promote_from_waiting_list,
    set_do_not_call,
    tomorrow_date,
    update_visit_status,
)
from app.rules import check_unavailability
from app.state import AgentState


def _get_visit_row(visit_id: int) -> dict | None:
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT * FROM visits WHERE id = %s", (visit_id,))
        return cur.fetchone()


def decision_node(state: AgentState) -> AgentState:
    visit_id = state["visit_id"]
    customer_id = state["customer_id"]
    visit_date_str = state.get("visit_date")
    visit_date = date.fromisoformat(visit_date_str) if visit_date_str else tomorrow_date()
    booked_slot = state.get("booked_slot", "")
    appliance = state.get("appliance", "appliance")
    user_input = state.get("user_input", "")
    extracted = state.get("extracted") or {}
    rag_answer = state.get("rag_answer")
    messages = list(state.get("messages", []))

    action = state.get("decision_action")
    needs_human = bool(state.get("needs_human", False))
    reason = state.get("human_reason", "") or extracted.get("reason", "")
    bot_reply = state.get("bot_reply", "")

    visit_row = _get_visit_row(visit_id)
    old_tech_id = visit_row["technician_id"] if visit_row else None
    old_slot = visit_row["slot"] if visit_row else booked_slot

    # 1. Safety / Urgent
    if state.get("safety_triggered") or extracted.get("urgency") == "urgent":
        action = "human_handoff_urgent"
        needs_human = True
        reason = reason or "Urgent safety hazard reported; escalated to human."
        update_visit_status(
            visit_id,
            "needs_human",
            urgency="urgent",
            needs_human=True,
            decision_reason=reason,
        )
        if not bot_reply:
            bot_reply = (
                "Please switch off and unplug the appliance if safe. "
                "I have marked this urgent and escalated to a human agent."
            )

    # 2. Opt-out (do_not_call)
    elif state.get("opt_out_triggered") or extracted.get("intent") == "opt_out":
        action = "opt_out_do_not_call"
        needs_human = True
        reason = reason or "Customer opted out; set do_not_call and flagged human."
        set_do_not_call(customer_id, visit_id, reason)
        if not bot_reply:
            bot_reply = (
                "I apologise for the inconvenience. We have set Do-Not-Call, stopped all retries, "
                "and flagged a human to review your booking."
            )

    # 3. Calling-node human handoffs (wrong key retries / no answer)
    elif action == "no_answer_keep_slot":
        needs_human = True
        reason = "No answer after 1 retry; kept existing slot until human decides."
        update_visit_status(
            visit_id,
            "needs_human",
            needs_human=True,
            decision_reason=reason,
        )

    elif action == "human_handoff":
        needs_human = True
        reason = reason or "Calling retries exhausted; escalated to human."
        update_visit_status(
            visit_id,
            "needs_human",
            needs_human=True,
            decision_reason=reason,
        )

    # 4. Calling-node key 1 confirm
    elif action == "confirm_visit":
        reason = f"Customer confirmed {appliance} visit for {booked_slot}."
        res = confirm_or_reschedule_visit(visit_id, booked_slot, visit_date, reason)
        if not res["ok"]:
            needs_human = True
            action = "human_handoff"
            reason = f"Could not confirm {booked_slot} ({res.get('error')}); escalated to human."
            update_visit_status(visit_id, "needs_human", needs_human=True, decision_reason=reason)
            bot_reply = "There was a scheduling conflict with your slot. Connecting you to a human agent."

    # 5. Cancel (key 2 or free-text cancel)
    elif action == "cancel_visit" or extracted.get("intent") == "cancel":
        action = "cancel_visit"
        reason = f"Customer cancelled {old_slot} visit."
        update_visit_status(visit_id, "cancelled", needs_human=False, decision_reason=reason)
        promoted = None
        if old_tech_id is not None:
            promoted = promote_from_waiting_list(old_tech_id, visit_date, old_slot)
        if promoted:
            reason += f" Backfilled from waiting list: {promoted['customer_name']}."
        if not bot_reply:
            bot_reply = f"Your {appliance} visit for {old_slot} has been cancelled."

    # 6. Customer says "Actually, I will not be home" after pressing 1
    elif check_unavailability(user_input) or (
        state.get("was_confirmed") and extracted.get("intent") == "reschedule" and not extracted.get("preferred_slot")
    ):
        action = "revoke_confirmation_ask_choice"
        needs_human = False
        reason = "Removed confirmed status after customer said they won't be home; slot kept until choice is clear."
        update_visit_status(visit_id, "reschedule_requested", needs_human=False, decision_reason=reason)
        bot_reply = (
            f"I've removed the confirmed status for {old_slot}. "
            "Would you like to reschedule to another slot (14-16 or 16-18) or cancel the visit?"
        )

    # 7. Customer question (answered from RAG + escalated to human)
    elif extracted.get("intent") == "question":
        action = "rag_answer_and_handoff"
        needs_human = True
        reason = "Answered from FAQ/price list; final cost or edge details require human follow-up."
        update_visit_status(visit_id, "needs_human", needs_human=True, decision_reason=reason)
        bot_reply = f"{rag_answer}\n(Connecting you to a human agent for final confirmation.)"

    # 8. Reschedule / confirm with a specific preferred_slot
    elif extracted.get("preferred_slot"):
        target_slot = extracted["preferred_slot"]
        reason = f"Customer requested slot {target_slot}."
        res = confirm_or_reschedule_visit(visit_id, target_slot, visit_date, reason)
        if res["ok"]:
            action = "rescheduled_confirmed"
            needs_human = False
            if target_slot != old_slot and old_tech_id is not None:
                promoted = promote_from_waiting_list(old_tech_id, visit_date, old_slot)
                if promoted:
                    reason += f" Freed {old_slot} filled by {promoted['customer_name']}."
            bot_reply = f"Done! Your {appliance} visit is scheduled for {target_slot} tomorrow."
            booked_slot = target_slot
        else:
            free = get_free_slots(visit_date)
            free_list = ", ".join(free.keys()) if free else "none"
            action = "slot_full_offer_alternatives"
            needs_human = False
            reason = f"Requested slot {target_slot} is full; offered free slots: {free_list}."
            update_visit_status(visit_id, "reschedule_requested", needs_human=False, decision_reason=reason)
            if free:
                bot_reply = (
                    f"Sorry, the {target_slot} slot is already full. "
                    f"Available slots tomorrow are: {free_list}. Which one would you prefer?"
                )
            else:
                needs_human = True
                bot_reply = "All slots tomorrow are full. Connecting you to a human agent."

    # 9. Tentative / vague afternoon ("after lunch, maybe") vs still unclear
    elif any(w in user_input.lower() for w in ("after lunch", "afternoon", "dopahar", "lunch ke baad")) and not state.get("tentative_asked"):
        action = "tentative_ask_slot"
        needs_human = False
        reason = "Tentative afternoon preference; asked customer to choose 14-16 or 16-18."
        update_visit_status(visit_id, "tentative", needs_human=False, decision_reason=reason)
        bot_reply = (
            "I've marked your visit as tentative. Could you please choose either 14-16 (2–4 PM) "
            "or 16-18 (4–6 PM)?"
        )

    # 10. Low confidence, LLM failure, or still unclear -> Human handoff
    else:
        action = action or "human_handoff"
        needs_human = True
        reason = reason or "Unclear request or low confidence (<0.7); escalated to human."
        update_visit_status(visit_id, "needs_human", needs_human=True, decision_reason=reason)
        bot_reply = "I'm connecting you to a human agent so we can confirm your visit accurately."

    if bot_reply and (not messages or messages[-1].get("text") != bot_reply):
        messages.append({"role": "agent", "text": bot_reply})

    # Log decision and transcript to MongoDB
    try:
        save_decision_log(
            visit_id=visit_id,
            customer_id=customer_id,
            action=action or "unknown",
            needs_human=needs_human,
            reason=reason,
            metadata={"slot": booked_slot, "extracted": extracted},
        )
        save_transcript(visit_id=visit_id, customer_id=customer_id, messages=messages)
    except Exception:
        pass

    return {
        **state,
        "booked_slot": booked_slot,
        "was_confirmed": action in ("confirm_visit", "rescheduled_confirmed"),
        "needs_human": needs_human,
        "human_reason": reason if needs_human else "",
        "decision_action": action,
        "decision_reason": reason,
        "bot_reply": bot_reply,
        "messages": messages,
        "next_step": "end",
    }
