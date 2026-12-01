# Results

All utterances are synthetic. `test_seen` uses phrasing templates the model trained on (new slot values, typos); `test_unseen` uses 2 held-out phrasing templates per intent, which is the honest number.

## Intent classification

| split | n | accuracy | macro-F1 |
|---|---|---|---|
| test_seen | 159 | 1.0 | 1.0 |
| test_unseen | 264 | 0.731 | 0.728 |

Most frequent confusions on unseen phrasing: vpn_issue -> access_request (12); email_problem -> hardware_issue (11); out_of_scope -> software_install (10); hardware_issue -> out_of_scope (10); meeting_room -> email_problem (10)

Confidence threshold on unseen phrasing (below the threshold the bot asks to rephrase, then hands over):

| threshold | share answered | accuracy when answered |
|---|---|---|
| 0.0 | 1.0 | 0.731 |
| 0.3 | 0.811 | 0.846 |
| 0.45 | 0.667 | 0.932 |
| 0.6 | 0.53 | 0.979 |
| 0.75 | 0.443 | 1.0 |

## Scripted-user conversations (slot answers from ground truth, self-service success by a fixed probability)

| phrasing | n | correct outcome | avg turns | p95 turn latency |
|---|---|---|---|---|
| seen_phrasing | 159 | 1.0 | 1.57 | 1.58 ms |
| unseen_phrasing | 264 | 0.659 | 1.64 | 1.6 ms |

Correct outcome = right deflection / handover / status answer, or a ticket in the right queue, or a self-service resolution for an intent that has an article. Per intent (unseen phrasing): password_reset 0.583, vpn_issue 0.25, software_install 0.958, access_request 1.0, hardware_issue 0.5, email_problem 0.5, printer_issue 0.5, meeting_room 0.75, ticket_status 0.708, human_request 1.0, out_of_scope 0.5

## Simulated month (1 500 conversations)

Traffic, user behaviour (P_SOLVE) and ticket resolution times are SIMULATED with fixed parameters; only the bot and the store are real code.

Containment 29.5%, self-service resolution 18.2%, handover 23.3%, tickets 1135, SLA breach 15.6%. See `results/dashboard.html`.
