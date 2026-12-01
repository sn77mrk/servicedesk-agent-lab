# Test strategy

| Level | What | Where |
|---|---|---|
| Functional | every flow end to end (slots, article, routing, labels, priority), status lookup, handover with transcript, deflection | `tests/test_bot.py` |
| Unit | entity extraction, typo-tolerant matching, secret redaction, priority matrix (monotone), SLA dates, every workflow transition (allowed and forbidden, table pinned) | `tests/test_nlu.py`, `tests/test_itsm.py` |
| Model | accuracy on seen and on HELD-OUT phrasing, confidence is informative, held-out templates really absent from training | `tests/test_nlu.py` |
| Non-functional | 30 concurrent users x 10 conversations: no lost or duplicated tickets, unique keys, p95 turn latency < 100 ms | `tests/test_bot.py`, `tests/test_itsm.py` |
| Contract | HTTP API validation and ticket lookup | `tests/test_api.py` |
| Evaluation | scripted-user conversations, confidence threshold sweep, simulated month | `scripts/run_eval.py` -> `results/` |

Tests were checked by mutation (removing redaction, the security-review rule, idempotency, the low-confidence handover, loosening a transition, ignoring damage in urgency).
Two mutants initially survived (a circular test of the transition table, a missing damage-only case); both tests were fixed.
