# Architecture

```
message --> redact secrets --> state machine (Conv)
              |  idle:   NLU (TF-IDF + logistic regression) -> intent, confidence
              |            confidence < threshold -> ask to rephrase; second time -> hand over
              |            out_of_scope -> deflect (2nd time offers a person); human_request -> hand over
              |            ticket_status -> read from the ITSM store
              |            flow intent -> fill slots from the text (rules), ask for the missing ones
              |  slot:*  parse the answer (typo tolerant); two misses -> hand over
              |  solved? yes -> resolved (no ticket); no -> ticket
              v
        ITSM store (SQLite): queue, priority = urgency x impact, SLA due time, workflow, history, idempotent create
```

| Platform concept (e.g. Copilot Studio, Helix) | Here |
|---|---|
| topic / skill | `flows.FLOWS` (slots, article, queue, direct-ticket flag) |
| trigger phrases | intent classifier trained on templates (`data.TEMPLATES`) |
| entities | `nlu.extract`, `nlu.match_choice` |
| queue / routing | `Flow.ticket_queue`, security-review rule for unapproved software |
| escalation to agent | `Bot._handover` (ticket with the full transcript, label `handover`) |
| knowledge | `data.ARTICLES` (self-service answers) |
| reports | `evaluation.simulate_month`, `dashboard.render` |

Decisions: the ticket idempotency key is `conversation_id:flow_run`, so a retry never duplicates a ticket and a second topic in the same chat gets its own;
secrets are redacted before anything is stored; every flow ends in exactly one of resolved / ticket / handover / deflected / status.
