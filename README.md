# servicedesk-agent-lab

[![ci](https://github.com/sn77mrk/servicedesk-agent-lab/actions/workflows/ci.yml/badge.svg)](https://github.com/sn77mrk/servicedesk-agent-lab/actions/workflows/ci.yml)

An **IT service desk conversational agent** built from scratch in Python: intents, dialogue flows with slots, self-service answers, **queues and SLA-based priorities**, an **ITSM ticket store** (workflow, history, idempotent create), a **hand-over to a human with the full transcript**, tests at several levels, **analytics and a dashboard**, and technical documentation.
It is the kind of thing a chatbot platform (Copilot Studio, BMC Helix and similar) provides as configuration; here every part is code that can be tested. **None of those platforms was used.**

> **All data is synthetic** (utterance templates, knowledge articles, users). The "month of traffic" is **simulated** with fixed assumptions. There is no LLM in the loop: the intent model is TF-IDF + logistic regression.

```
message -> redact secrets -> state machine -> intent (confidence) -> slots -> self-service article -> solved? -> ticket (queue, P1-P4, SLA)
                                                  |                                                              \-> or hand over to a person
                                                  \-> low confidence: ask to rephrase, then hand over
```
Details: `docs/ARCHITECTURE.md` (mapping to platform concepts), `docs/TEST_STRATEGY.md`, `docs/RUNBOOK.md`.

## What is in it
| Part | File | Notes |
|---|---|---|
| Intent model + entities | `nlu.py` | word + char n-gram TF-IDF, logistic regression, confidence; typo-tolerant slot matching; urgency / impact / damage cues; secret redaction |
| Flows (topics) | `flows.py` | 8 flows: password, VPN, software (approved vs needs security review), access (manager approval), hardware, email, printer, meeting room; plus ticket status, human request, out of scope |
| ITSM store | `itsm.py` | 6 queues, urgency x impact -> P1-P4, SLA due time, status workflow with forbidden transitions, history, idempotency key |
| Engine | `bot.py` | slot filling, fallbacks, hand-over, one ticket per conversation flow, thread-safe |
| Evaluation | `evaluation.py`, `scripts/run_eval.py` | NLU on seen and **held-out phrasing**, scripted-user conversations, confidence sweep, simulated month |
| Dashboard | `dashboard.py` -> `results/dashboard.html` | static HTML with inline SVG |
| API | `api.py` | `POST /message`, `GET /tickets/{key}`, `GET /healthz` |

## Results (`results/REPORT.md`)
| Intent classification | n | accuracy | macro-F1 |
|---|---|---|---|
| phrasing seen in training (new slot values, typos) | 159 | 1.00 | 1.00 |
| **held-out phrasing** (2 templates per intent never trained on) | 264 | **0.73** | 0.73 |

The 1.00 only shows that the model learns the templates; the honest number is 0.73. The confidence threshold trades coverage for accuracy on held-out phrasing:

| threshold | share answered | accuracy when answered |
|---|---|---|
| 0.0 | 1.00 | 0.73 |
| 0.30 | 0.81 | 0.85 |
| **0.45 (default)** | 0.67 | 0.93 |
| 0.60 | 0.53 | 0.98 |

Scripted-user conversations (right outcome = right deflection, hand-over or status answer, a ticket in the right queue, or a self-service resolution): **1.00 on seen phrasing, 0.66 on held-out phrasing**, p95 turn latency about 1.6 ms. On held-out phrasing, access and software requests are almost always right (1.00 / 0.96), while VPN (0.25), hardware, e-mail and printer (0.5) are the weak intents.

Simulated month (1 500 conversations; behaviour and resolution times are assumptions): containment 29.5%, self-service resolution 18.2%, hand-over 23.3%, 1 135 tickets, SLA breach 15.6%.
Treat these as a demonstration of the reporting, not as a forecast.

## Tests
46 tests, `mypy --strict` clean, CI on every push. Functional (every flow), unit (priority matrix is monotone, every workflow transition allowed or forbidden), model (held-out phrasing, confidence is informative), non-functional (30 concurrent users: no lost or duplicated tickets, unique keys, p95 latency), API contract.
Mutation checks: removing redaction, the security-review rule, idempotency, the low-confidence hand-over, loosening a transition, or ignoring damage in urgency each make a test fail. Two mutants first survived (a test that read the very table it tested; a case where urgency was masked by other cues) and were fixed.

## Run
```bash
bash scripts/run_all.sh                                   # install, mypy, tests, evaluation -> results/
uvicorn --factory sdbot.api:create_app --port 8000        # then POST /message {"conversation_id":"c1","text":"please install Docker"}
```

## Limitations (honest list)
* Synthetic template language: real users write messier text, in several languages. Held-out accuracy 0.73 is already a warning; the bot prefers to ask or hand over below the threshold.
* No LLM, no knowledge retrieval beyond one fixed article per topic, no multi-intent messages, no Polish.
* Simulated traffic: containment, SLA breach and handover rates depend on assumptions (`P_SOLVE`, resolution-time distributions) and say nothing about a real service desk.
* The ITSM store is SQLite and a deliberately small model of Jira Service Management / BMC Helix: no assignment to people, no approvals engine (approval is a label), no SLA clocks pausing on "Waiting for customer".
* No authentication on the API, no persistence of conversation state (in memory), single process.
