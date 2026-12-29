"""Detail agent: extracts structured JSON (EN/HI/Hinglish) and answers FAQ questions via RAG."""

from langchain_core.messages import HumanMessage, SystemMessage

from app.db.mongo import save_extracted_json
from app.llm import get_llm
from app.rag.retriever import retrieve_context
from app.rules import check_unavailability
from app.state import AgentState, ExtractedDetails

EXTRACTION_SYSTEM_PROMPT = """You are a detail-extraction assistant for a home appliance repair service.
Customers may reply in English, Hindi, or Hinglish.
Extract their intent and details into the required JSON schema.

Rules:
- Valid slots are ONLY: "09-11", "11-13", "14-16", "16-18", or null.
- Never invent a slot. If the customer says something vague like "after lunch, maybe" or "shaam ko dekhte hain",
  set preferred_slot=null, intent="unclear" or "reschedule", confidence <= 0.6, needs_human=true,
  and explain in reason that the exact slot (14-16 or 16-18) needs clarification.
- If the customer asks about price, cost, warranty, hours, or service policy, set intent="question".
- If the customer says they will not be home / unavailable after previously confirming, set intent="reschedule" or "unclear" (never "confirm").
- Set confidence between 0 and 1. If unsure, set confidence < 0.7 and needs_human=true.
"""

QA_SYSTEM_PROMPT = """You are a helpful customer support assistant for a home appliance repair service.
Answer the customer's question using ONLY the provided FAQ and Price List context.
Rules:
- Never invent a price, discount, or slot not in the context.
- If the customer asks for the final repair cost, share only the standard inspection fee / estimate range from the price list,
  explicitly state that the final cost is not known until the technician inspects the appliance, and keep it brief.
- If the answer is not in the context, say clearly that you don't have that information and a human agent will assist.
"""


def detail_node(state: AgentState, timeout_override: float | None = None) -> AgentState:
    user_input = state.get("user_input", "")
    visit_id = state.get("visit_id")
    customer_id = state["customer_id"]
    booked_slot = state.get("booked_slot", "")
    appliance = state.get("appliance", "")
    was_confirmed = state.get("was_confirmed", False)
    messages = list(state.get("messages", []))

    try:
        rag_context = retrieve_context(user_input, k=3)
        llm = get_llm(timeout_override=timeout_override)
        structured_llm = llm.with_structured_output(ExtractedDetails)

        context_note = (
            f"Customer booked slot: {booked_slot}, appliance: {appliance}, "
            f"previously_confirmed: {was_confirmed}.\n"
            f"Customer message: {user_input}"
        )
        extracted_obj: ExtractedDetails = structured_llm.invoke(
            [
                SystemMessage(content=EXTRACTION_SYSTEM_PROMPT),
                HumanMessage(content=context_note),
            ]
        )
        extracted = extracted_obj.model_dump()

        # Rule overrides on top of LLM output
        if check_unavailability(user_input):
            extracted["intent"] = "reschedule"
            extracted["preferred_slot"] = None
            extracted["needs_human"] = False
            extracted["reason"] = "Customer stated they will not be home; override earlier confirmation."

        if extracted["confidence"] < 0.7:
            extracted["needs_human"] = True

        rag_answer: str | None = None
        if extracted["intent"] == "question":
            qa_resp = llm.invoke(
                [
                    SystemMessage(content=QA_SYSTEM_PROMPT),
                    HumanMessage(
                        content=f"Context:\n{rag_context}\n\nCustomer question: {user_input}"
                    ),
                ]
            )
            rag_answer = str(qa_resp.content).strip()
            # Cost/unknown questions always involve human follow-up
            extracted["needs_human"] = True

        save_extracted_json(visit_id, customer_id, user_input, extracted)

        return {
            **state,
            "extracted": extracted,
            "rag_answer": rag_answer,
            "needs_human": extracted["needs_human"],
            "human_reason": extracted["reason"] if extracted["needs_human"] else state.get("human_reason", ""),
            "next_step": "decision",
        }

    except Exception as exc:
        # Never crash or guess on LLM failure / timeout -> hand off to human
        fallback = {
            "intent": "unclear",
            "appliance": appliance or None,
            "problem": state.get("problem") or None,
            "landmark": state.get("landmark") or None,
            "preferred_slot": None,
            "language": "en",
            "urgency": "normal",
            "confidence": 0.0,
            "needs_human": True,
            "reason": f"LLM failed or timed out: {exc}",
        }
        try:
            save_extracted_json(visit_id, customer_id, user_input, fallback)
        except Exception:
            pass

        return {
            **state,
            "extracted": fallback,
            "rag_answer": None,
            "needs_human": True,
            "human_reason": fallback["reason"],
            "decision_action": "llm_error_human_handoff",
            "messages": messages,
            "next_step": "decision",
        }
