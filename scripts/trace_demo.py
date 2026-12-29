"""Generate 1 successful and 1 real reproducible failed LangSmith trace."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import get_settings
from app.graph import run_turn
from scripts.chat import load_visit_state
from scripts.seed import seed


def main() -> None:
    settings = get_settings()
    if not settings.langchain_tracing_v2 or not settings.langchain_api_key or "your_" in settings.langchain_api_key:
        print("NOTE: Set LANGCHAIN_TRACING_V2=true and a valid LANGCHAIN_API_KEY in .env to upload traces to LangSmith.\n")

    seed()

    print("1) Running SUCCESSFUL trace (Case 5: full slot -> offer free slots)...")
    s1 = load_visit_state(7)
    s1 = run_turn(s1, "Please move my visit to 09-11")
    print(f"   Action: {s1.get('decision_action')} | Reply: {s1.get('bot_reply')}\n")

    print("2) Running FAILED trace (real reproducible model timeout -> human handoff)...")
    s2 = load_visit_state(9)
    s2 = run_turn(s2, "AC cooling nahi kar raha, kal 14-16 kar do", timeout_override=0.001)
    print(f"   Action: {s2.get('decision_action')} | needs_human={s2.get('needs_human')} | Reason: {s2.get('decision_reason')}\n")

    print("Done! Open https://smith.langchain.com -> Project:", settings.langchain_project)
    print("Share the URLs of both runs (one success, one timeout fallback).")


if __name__ == "__main__":
    main()
