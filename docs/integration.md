# Integration Design (Booking Platform, Telephony, Databases & Reliability)

```mermaid
flowchart LR
    BP[Booking Platform] -->|POST /bookings/sync| PG[(PostgreSQL<br/>Bookings & Schedule)]
    SCHED[Evening Batch Job] -->|Queue Calls| TEL[Telephony Gateway<br/>Twilio / Exotel]
    TEL -->|POST /webhooks/call-event<br/>DTMF / Transcript| LG[LangGraph Agent Engine<br/>Calling + Detail RAG + Decision]
    LG -->|ACID Transactions<br/>UNIQUE slot lock| PG
    LG -->|Transcripts & Logs| MG[(MongoDB)]
    LG -->|POST /webhooks/schedule-updated| BP
    LG -->|Urgent / Low Confidence| HD[Human Agent Dashboard]
```

## 1. End-to-End Architecture
- **Trigger & Batch Orchestrator**: Every evening (e.g., 6:00 PM), a scheduled job queries tomorrow's `pending_confirmation` visits from PostgreSQL and pushes call tasks onto a queue (e.g., Redis/Celery or SQS) with rate-limiting.
- **Telephony / Voice Gateway (Optional Production Layer)**: Outbound calls go through Twilio or Exotel. DTMF key presses (`1`, `2`, `3`, `7`) and speech-to-text transcripts arrive at our backend via signed HTTPS webhooks. Our LangGraph engine runs identically on text transcripts or voice-converted text.

## 2. Booking Platform APIs & Webhooks
- **Inbound Sync (`POST /api/v1/bookings/sync`)**: Booking platform pushes tomorrow's 10 bookings, 3 technicians, and 4 waitlisted customers into PostgreSQL before the calling window starts.
- **Telephony Webhook (`POST /api/v1/webhooks/call-event`)**: Receives `call_id`, `visit_id`, `attempt_no`, `dtmf_digit`, `transcript`, and `event_type` (`answered`, `no_answer`, `completed`).
- **Outbound Status Webhook (`POST /api/v1/webhooks/schedule-updated`)**: Notifies the booking platform and technician app whenever a visit is `confirmed`, `cancelled`, `rescheduled`, backfilled from `waiting_list`, or flagged `needs_human`.
- **Human Agent Dashboard API (`GET /api/v1/handoffs`)**: Surfaces urgent safety cases, low-confidence extractions (`< 0.7`), and pricing questions sorted by urgency.

## 3. Database Split & Schema Responsibilities
- **PostgreSQL (System of Record)**: `customers`, `technicians`, `visits`, `waiting_list`, `call_responses`, `final_schedule`. Enforces `UNIQUE (technician_id, visit_date, slot)` inside ACID transactions so concurrent reschedules or backfills can never double-book a technician.
- **MongoDB (Audit & AI Telemetry)**: `transcripts`, `extracted_json`, `agent_decision_logs`. Stores variable-length multilingual conversations, raw LLM JSON outputs, and human-handoff reasons without rigid migrations.

## 4. Retries, Idempotency & Failure Handling
- **Idempotency**: Every webhook carries an `idempotency_key` (`call_id + turn_number`). Duplicate webhook deliveries are ignored without re-running the LLM or duplicating `call_responses`.
- **Retries**:
  - `no_answer`: 1 automated retry (spaced 15 minutes apart in production), then `needs_human = true` while keeping the slot.
  - `wrong_key`: up to 2 menu repeats, then `needs_human = true`.
  - `do_not_call`: immediately halts all pending/future retries for that customer.
- **Failure Handling**:
  - **LLM timeout / API error**: Caught with `max_retries=0` and a strict timeout; never crashes or guesses—immediately routes to `needs_human = true`.
  - **Slot conflict (`UniqueViolation`)**: Transaction rolls back cleanly and offers remaining free slots (`14-16`, `16-18`) or escalates to a human.
  - **Webhook delivery failure**: Outbound notifications use exponential backoff with a dead-letter queue for manual replay.
