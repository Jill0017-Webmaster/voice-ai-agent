# Voice AI Agent — Home Appliance Repair Confirmation System

A LangGraph-based multi-agent text-simulation system that confirms tomorrow's appliance repair visits, collects customer details in English/Hindi/Hinglish, answers FAQ & pricing questions via RAG, and builds a conflict-free technician schedule.

## Architecture Overview

- **LangGraph State Machine** (`app/graph.py`): Shared `AgentState` routed across 3 agents plus deterministic Python safety/rule guards (`app/rules.py`).
  1. **Calling Agent** (`app/agents/calling.py`): Simulates the IVR menu (`1` confirm, `2` cancel, `3` reschedule), tracks retries, and logs every response.
  2. **Detail Agent** (`app/agents/detail.py`): Uses Pydantic structured output + multilingual RAG (`app/rag/retriever.py`) to extract problem, landmark, slot, language, urgency, and confidence.
  3. **Decision Agent** (`app/agents/decision.py`): Updates tomorrow's schedule inside PostgreSQL transactions, fills freed slots from the waiting list, and routes urgent/unclear/low-confidence cases to human handoff.

## Why Two Databases?

- **PostgreSQL** stores structured, relational, transactional data (`customers`, `technicians`, `visits`, `waiting_list`, `call_responses`, `final_schedule`) where `UNIQUE (technician_id, visit_date, slot)` and ACID transactions prevent double booking.
- **MongoDB** stores flexible, semi-structured, append-heavy logs (`transcripts`, `extracted_json`, `agent_decision_logs`) whose schemas evolve across turns and languages.

## Setup (Step-by-Step)

1. **Create and activate a virtual environment**
   ```bash
   cd voice-agent
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

2. **Configure environment variables**
   ```bash
   cp .env.example .env
   # Edit .env and add your GOOGLE_API_KEY or GROQ_API_KEY and LANGCHAIN_API_KEY
   ```

3. **Start PostgreSQL and MongoDB**
   ```bash
   docker compose up -d
   python scripts/seed.py
   ```

4. **Run interactive call simulation**
   ```bash
   python scripts/chat.py --visit-id 1
   ```

5. **Run all 8 test cases & automated tests**
   ```bash
   python scripts/run_cases.py
   python -m pytest -v
   ```

6. **Generate LangSmith success & failure traces**
   *(Set `LANGCHAIN_TRACING_V2=true` and `LANGCHAIN_API_KEY` in `.env` first.)*
   ```bash
   python scripts/trace_demo.py
   ```

## Documentation
- Flow diagram: `docs/flow.md`
- Integration design: `docs/integration.md`
- Test results & DB queries: `docs/results.md`
- Review Q&A, demo script, email & checklist: `docs/review_qa.md`
- Mixed HI/EN JSONL examples: `data/training.jsonl`

## Project Structure
```text
voice-agent/
  docker-compose.yml  .env.example  requirements.txt  pyproject.toml  README.md
  app/
    config.py  llm.py  state.py  graph.py  rules.py
    agents/    calling.py  detail.py  decision.py
    rag/       faq.md  prices.md  retriever.py
    db/        schema.sql  postgres.py  mongo.py
  scripts/     seed.py  chat.py  run_cases.py  trace_demo.py
  tests/       test_rules.py  test_cases.py
  data/        training.jsonl
  docs/        flow.md  integration.md  results.md  review_qa.md
```
