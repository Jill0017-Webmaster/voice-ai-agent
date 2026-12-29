"""Deterministic Python rules for safety, opt-out, key presses, and slots."""

import re

VALID_SLOTS = ("09-11", "11-13", "14-16", "16-18")

MENU_PROMPT = (
    "Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule."
)

SAFETY_KEYWORDS = (
    "burning",
    "burn",
    "smoke",
    "spark",
    "sparking",
    "shock",
    "short circuit",
    "fire",
    "jalne",
    "jal raha",
    "jal rahi",
    "dhuan",
    "dhuwan",
    "chingari",
    "current",
    "karant",
    "धुआं",
    "धुआँ",
    "जलने",
    "जल रहा",
    "चिंगारी",
    "करंट",
    "आग",
)

OPT_OUT_PHRASES = (
    "do not call",
    "don't call",
    "dont call",
    "stop calling",
    "never call",
    "remove my number",
    "unsubscribe",
    "call mat karo",
    "mat call karo",
    "dobara call mat",
    "phone mat karo",
    "मत कॉल करो",
    "कॉल मत करो",
    "दोबारा कॉल मत",
)

UNAVAILABLE_PHRASES = (
    "will not be home",
    "won't be home",
    "not be home",
    "not at home",
    "ghar par nahi",
    "ghar pe nahi",
    "available nahi",
    "not available",
)


def check_safety(text: str) -> bool:
    """Return True if any safety hazard keyword (EN/HI/Hinglish) appears."""
    lowered = text.lower()
    return any(kw in lowered for kw in SAFETY_KEYWORDS)


def check_opt_out(text: str) -> bool:
    """Return True if the customer asks not to be called again."""
    lowered = text.lower()
    return any(phrase in lowered for phrase in OPT_OUT_PHRASES)


def check_unavailability(text: str) -> bool:
    """Return True if the customer says they will not be home."""
    lowered = text.lower()
    return any(phrase in lowered for phrase in UNAVAILABLE_PHRASES)


def parse_menu_input(text: str) -> str:
    """
    Classify raw customer input as:
    'no_answer' | '1' | '2' | '3' | 'wrong_key' | 'free_text'
    """
    cleaned = text.strip().lower()
    if cleaned in ("", "no_answer", "[no_answer]", "<no_answer>", "timeout", "none"):
        return "no_answer"

    # Match standalone digit or "press X"
    m = re.fullmatch(r"(?:press\s+)?([0-9*#])", cleaned)
    if m:
        key = m.group(1)
        if key in ("1", "2", "3"):
            return key
        return "wrong_key"

    return "free_text"
