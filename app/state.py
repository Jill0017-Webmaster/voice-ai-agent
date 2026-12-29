"""Shared LangGraph state and Pydantic structured output schemas."""

from typing import Literal, Optional, TypedDict
from pydantic import BaseModel, Field


class ExtractedDetails(BaseModel):
    """Structured output returned by the Detail agent."""

    intent: Literal["confirm", "cancel", "reschedule", "question", "opt_out", "unclear"]
    appliance: Optional[str] = None
    problem: Optional[str] = None
    landmark: Optional[str] = None
    preferred_slot: Optional[Literal["09-11", "11-13", "14-16", "16-18"]] = None
    language: Literal["hi", "en", "hinglish"] = "en"
    urgency: Literal["normal", "urgent"] = "normal"
    confidence: float = Field(ge=0.0, le=1.0)
    needs_human: bool = False
    reason: str


class AgentState(TypedDict, total=False):
    # Visit & customer context
    visit_id: int
    customer_id: int
    customer_name: str
    visit_date: str
    booked_slot: str
    appliance: str
    problem: str
    landmark: str

    # Turn input & counters
    user_input: str
    attempt_no: int
    wrong_key_retries: int
    no_answer_retries: int

    # Calling & rule flags
    menu_choice: Optional[str]
    was_confirmed: bool
    tentative_asked: bool
    safety_triggered: bool
    opt_out_triggered: bool

    # Detail & RAG outputs
    extracted: Optional[dict]
    rag_answer: Optional[str]

    # Decision & handoff
    needs_human: bool
    human_reason: str
    decision_action: Optional[str]
    decision_reason: str

    # Conversation & routing
    bot_reply: str
    messages: list[dict[str, str]]
    next_step: str
