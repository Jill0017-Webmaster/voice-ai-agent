# Voice AI Agent — LangGraph Flow Diagram

```mermaid
flowchart TD
    START([Customer Turn Input]) --> CALLING[Calling Agent]
    CALLING --> SAFETY{Safety Keyword?<br/>burning / smoke / spark / shock / धुआं / करंट}
    SAFETY -- Yes --> URGENT[Urgent: Switch Off & Unplug<br/>needs_human = true]
    URGENT --> DECISION

    SAFETY -- No --> OPTOUT{Opt-Out?<br/>do not call / mat call karo}
    OPTOUT -- Yes --> DNC[Set do_not_call = true<br/>Stop Retries & Flag Human]
    DNC --> DECISION

    OPTOUT -- No --> PARSE{Parse Input}
    PARSE -- "Key 1 (Confirm)" --> DECISION
    PARSE -- "Key 2 (Cancel)" --> DECISION
    PARSE -- "Key 3 (Reschedule)" --> ASK_SLOT[Ask Preferred Slot] --> END_TURN([Wait Next Turn])
    PARSE -- "Wrong Key" --> WK_RETRY{Retries > 2?}
    WK_RETRY -- No --> REPEAT[Repeat Menu] --> END_TURN
    WK_RETRY -- Yes --> DECISION
    PARSE -- "No Answer" --> NA_RETRY{Retries > 1?}
    NA_RETRY -- No --> RETRY_ONCE[Retry Call Once] --> END_TURN
    NA_RETRY -- Yes --> DECISION

    PARSE -- "Free Text (EN/HI/Hinglish)" --> DETAIL[Detail Agent<br/>LLM Structured JSON + FAISS RAG]
    DETAIL -- "LLM Error / Timeout" --> DECISION
    DETAIL -- "Extracted JSON / RAG Answer" --> DECISION

    DECISION[Decision Agent] --> DB_PG[(PostgreSQL<br/>visits, final_schedule,<br/>waiting_list, call_responses)]
    DECISION --> DB_MG[(MongoDB<br/>transcripts, extracted_json,<br/>agent_decision_logs)]
    DECISION --> END_TURN
```
