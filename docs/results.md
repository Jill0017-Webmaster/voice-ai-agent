# Test Results & Database Queries

## 8 Assignment Test Cases

| # | Scenario | Expected Behaviour | Observed Action | Status |
|---|---|---|---|---|
| 1 | Presses `7` | Log wrong key, repeat menu, after 2 retries send to human | `human_handoff` (`wrong_key_retries=3`, `needs_human=True`) | PASS |
| 2 | No answer | Log it, retry once, send to human, keep slot | `no_answer_keep_slot` (slot `09-11` kept, `needs_human=True`) | PASS |
| 3 | Presses `1`, then `"Actually, I will not be home"` | Remove confirmed status, ask reschedule/cancel, don't free slot yet | `revoke_confirmation_ask_choice` (`was_confirmed=False`, `status=reschedule_requested`) | PASS |
| 4 | `"Come sometime after lunch, maybe"` | Mark tentative, ask `14-16` or `16-18`; if still unclear, send to human | `tentative_ask_slot` -> `human_handoff` | PASS |
| 5 | Asks for full slot (`09-11`) | Offer free slots (`14-16`, `16-18`), never double book | `slot_full_offer_alternatives` | PASS |
| 6 | Burning smell | Mark urgent, tell to switch off & unplug if safe, human at once | `human_handoff_urgent` (`urgency=urgent`, `needs_human=True`) | PASS |
| 7 | `"How much will the repair cost?"` | Share only price list info, say final cost unknown, send to human | `rag_answer_and_handoff` (`needs_human=True`) | PASS |
| 8 | `"Do not call me again"` | Apologise, set `do_not_call`, stop retries, flag human | `opt_out_do_not_call` (`do_not_call=True`, `needs_human=True`) | PASS |

## PostgreSQL Query: Tomorrow's Schedule by Technician

```sql
SELECT
    t.name AS technician_name,
    fs.slot,
    c.name AS customer_name,
    c.phone,
    c.landmark,
    v.appliance,
    v.problem,
    fs.status,
    fs.decision_reason
FROM final_schedule fs
JOIN technicians t ON t.id = fs.technician_id
JOIN customers c ON c.id = fs.customer_id
JOIN visits v ON v.id = fs.visit_id
WHERE fs.visit_date = CURRENT_DATE + INTERVAL '1 day'
ORDER BY t.id, fs.slot;
```

## MongoDB Sample Document (`agent_decision_logs`) & Query

Sample saved document:
```json
{
  "_id": "6770a1b2c3d4e5f600000001",
  "visit_id": 5,
  "customer_id": 5,
  "action": "human_handoff_urgent",
  "needs_human": true,
  "reason": "Safety hazard reported (burning/smoke/spark/shock).",
  "metadata": {
    "slot": "11-13",
    "extracted": {}
  },
  "created_at": "2026-12-30T03:00:00Z"
}
```

Query finding cases sent to a human:
```javascript
db.agent_decision_logs.find({ needs_human: true }).sort({ created_at: -1 })
```
