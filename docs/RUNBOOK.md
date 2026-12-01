# Runbook (how to operate the bot)

* Start: `uvicorn --factory sdbot.api:create_app --port 8000`; probe `GET /healthz`. The intent model trains at start-up (about a second) from the synthetic templates; replace `data.generate()` with real labelled conversations in production.
* Tickets: `GET /tickets/SD-1001`. Store path is the `Store(db)` argument (SQLite file); WAL is on for file databases.
* Tuning: `Bot(threshold=...)`. Higher means fewer wrong answers and more rephrase prompts and handovers (see the sweep in `results/REPORT.md`).
* Adding a topic: add templates to `data.TEMPLATES` (at least 6, the last 2 are held out for testing), a `Flow` in `flows.py`, an article if it has self-service, a row in `EXPECTED_QUEUE` is derived automatically; add a test in `tests/test_bot.py`.
* Handover queue: `Service Desk L1`, label `handover` plus the reason. Passwords and PINs typed by users are redacted before storage.
* Known failure modes: unseen phrasing (about 1 in 4 intents wrong at threshold 0), so low-confidence answers are rephrased or handed over rather than guessed.
