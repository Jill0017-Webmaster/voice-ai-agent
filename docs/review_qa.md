# 20-Minute Review Prep: Q&A, Demo Script, Email Draft & Final Checklist

## 15 Likely Review Questions & Short Answers

1. **Why use LangGraph instead of a simple `if/else` script?**
   LangGraph gives us a shared typed `AgentState` and clean conditional routing between Calling, Detail (RAG), and Decision nodes, making multi-turn state and LangSmith tracing explicit.
2. **Why handle safety, opt-out, and key presses in plain Python instead of the LLM?**
   Plain Python is deterministic, instant (0 ms), and never hallucinates or fails—even if the LLM is rate-limited or times out.
3. **What happens if the customer says something dangerous in Hindi or Hinglish?**
   `check_safety()` checks English, Hindi (Devanagari), and Hinglish keywords (`jalne`, `dhuan`, `धुआं`, `चिंगारी`, `करंट`) before anything else, marks `urgency = 'urgent'`, tells them to switch off & unplug if safe, and escalates to a human.
4. **How do you prevent double booking when two customers want the same slot?**
   PostgreSQL has `UNIQUE (technician_id, visit_date, slot)` on `final_schedule` and a partial unique index on `visits`. `confirm_or_reschedule_visit` runs inside a transaction with `FOR UPDATE` and catches `UniqueViolation`.
5. **Why use both PostgreSQL and MongoDB?**
   PostgreSQL enforces relational integrity and ACID slot uniqueness; MongoDB stores flexible, append-heavy transcripts, extracted JSON, and decision logs.
6. **Why does the waiting list only fill *freed* slots and not spare slots?**
   Tomorrow starts with 10 bookings across 12 technician slots (2 spare slots at `14-16` and `16-18`). Keeping spare slots open lets confirmed customers reschedule without immediately losing all afternoon capacity.
7. **How does your RAG support Hindi, English, and Hinglish?**
   `app/rag/retriever.py` uses `paraphrase-multilingual-MiniLM-L12-v2` with FAISS so queries in Hindi, Hinglish, or English match the English `faq.md` and `prices.md` chunks.
8. **How do you stop the LLM from inventing prices or slots?**
   `ExtractedDetails` restricts `preferred_slot` via Pydantic `Literal`, and `QA_SYSTEM_PROMPT` forces answers strictly from retrieved RAG context—never guessing final repair costs.
9. **What happens when `confidence < 0.7`?**
   `detail_node` forces `needs_human = True`, and `decision_node` escalates to a human instead of mutating the confirmed schedule.
10. **What if the customer presses `1` and later says `"Actually, I will not be home"`?**
    The latest statement overrides the earlier key press. `decision_node` removes `confirmed` status (`reschedule_requested`) and asks to reschedule or cancel without freeing the slot until they choose.
11. **What if the LLM times out or returns an API error?**
    `get_llm()` sets `max_retries=0` and a strict timeout; `detail_node` catches any exception and routes to `llm_error_human_handoff` (`needs_human = True`).
12. **How do you handle `"Do not call me again"`?**
    `check_opt_out()` sets `customers.do_not_call = TRUE` in Postgres, stops all retries, apologises, and flags a human to check the booking.
13. **How would you add real phone calls later?**
    Keep the exact same LangGraph graph; plug Twilio/Exotel webhooks into `POST /webhooks/call-event` to pass DTMF digits and ASR transcripts into `run_turn()`.
14. **Why did you use `FOR UPDATE ... SKIP LOCKED` on `waiting_list`?**
    If two cancellations happen concurrently, each transaction locks and promotes a different waitlisted customer without blocking or double-promoting.
15. **How did you test everything?**
    `tests/test_rules.py` tests deterministic rules in isolation, and `scripts/run_cases.py` / `tests/test_cases.py` run all 8 required scenarios end-to-end against real Postgres, MongoDB, FAISS, and Groq.

---

## 3-Minute Demo Video Script

- **0:00–0:30 (Problem & Architecture):** Show `README.md` and `docs/flow.md`. Explain the scenario (10 visits, 3 technicians, 4 waitlisted) and why Calling -> Detail (RAG) -> Decision share one LangGraph state across Postgres + MongoDB.
- **0:30–1:15 (Database & Seed):** Run `docker compose up -d && python scripts/seed.py`. Show 10 bookings (09-11 & 11-13 full, 14-16 & 16-18 have 1 spare each).
- **1:15–2:15 (Interactive Call Simulation):** Run `python scripts/chat.py --visit-id 1`. Press `1` (confirmed), then type `Actually, I will not be home` (confirmed removed), then `14-16` (rescheduled + `09-11` backfilled from waiting list).
- **2:15–2:45 (All 8 Test Cases & Pytest):** Run `python scripts/run_cases.py` and `python -m pytest -v`, showing 8/8 PASS.
- **2:45–3:00 (LangSmith & Wrap-up):** Show the 2 LangSmith traces (1 success, 1 real `0.001s` timeout handled cleanly by human handoff).

---

## Email Draft to Team Shramii

**Subject:** Re: Voice AI Agent Intern Assignment — Jill Tailor

Hi Team Shramii,

Please find my completed **Voice AI Agent** intern assignment below:

- **GitHub Repository:** `<INSERT_REPO_URL>`
- **3-Minute Demo Video:** `<INSERT_VIDEO_URL>`
- **LangSmith Successful Trace:** https://aws.smith.langchain.com/public/734c0364-9542-42f6-b0f4-a99f7c5ac982/r
- **LangSmith Timeout/Failure Trace (Human Handoff):** https://aws.smith.langchain.com/public/8e8b02cd-b581-4d26-9861-e8a1a2066acb/r

### Included in the Repository
- **Flow Diagram:** `docs/flow.md` (Mermaid flowchart of Calling, Detail + RAG, Decision, and Human Handoff)
- **Integration Design:** `docs/integration.md` (1-page architecture covering APIs, webhooks, DBs, retries, idempotency, failure handling)
- **Test Results & DB Queries:** `docs/results.md` (all 8 test cases passing + Postgres & MongoDB queries)
- **10 Mixed Hindi/English JSONL Examples:** `data/training.jsonl`
- **One-Command Runner & Tests:** `python scripts/run_cases.py` and `python -m pytest -v`

Thank you for the opportunity—I look forward to walking through every component in the 20-minute review!

Best regards,  
**Jill Tailor**

---

## Final Checklist (Against Prompt Requirements)
- [x] LangGraph single graph with shared typed state, conditional routing, and human handoff (`app/graph.py`, `app/state.py`)
- [x] Calling, Detail (with Pydantic structured output), and Decision agents (`app/agents/`)
- [x] Plain Python rules for safety (EN/HI/Hinglish), opt-out, and key presses (`app/rules.py`)
- [x] Multilingual local RAG over FAQ + Price List (`app/rag/faq.md`, `prices.md`, `retriever.py`)
- [x] PostgreSQL + MongoDB via `docker-compose.yml` with `UNIQUE (technician_id, visit_date, slot)` and transactional conflict handling
- [x] Mock data seeded: 10 bookings (3, 3, 2, 2), 3 technicians, 4 waiting list (`scripts/seed.py`)
- [x] All 8 test cases + automated `pytest` suite (`scripts/run_cases.py`, `tests/`)
- [x] 10 JSONL examples (`data/training.jsonl`)
- [x] Mermaid flow diagram, 1-page integration design, results table, review Q&A (`docs/`)
- [x] Reproducible LangSmith success + timeout-failure trace script (`scripts/trace_demo.py`)
- [x] *Assignment PDF cross-check*: Verified against `Shramii - AI-ML Interns Assignment (2).pdf` (all 3 pages, 4 tasks, 2 DBs, 8 test cases, 10 JSONL, and all submission items match 100%).
