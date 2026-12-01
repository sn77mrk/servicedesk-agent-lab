#!/usr/bin/env python3
"""Train the intent model, evaluate NLU and conversations, simulate a month, write results/."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from sdbot import data, dashboard, evaluation as ev  # noqa: E402
from sdbot.nlu import IntentClassifier  # noqa: E402


def main() -> None:
    utts = data.generate()
    sets = data.split(utts)
    clf = IntentClassifier().fit([u.text for u in sets["train"]], [u.intent for u in sets["train"]])
    nlu = ev.nlu_eval(clf, sets)
    conv = {"seen_phrasing": ev.conversation_eval(clf, sets["test_seen"]), "unseen_phrasing": ev.conversation_eval(clf, sets["test_unseen"])}
    month = ev.simulate_month(clf, sets["test_seen"] + sets["test_unseen"])
    out = ROOT / "results"
    out.mkdir(exist_ok=True)
    (out / "report.json").write_text(json.dumps({"nlu": nlu, "conversations": conv, "month": month}, indent=1))
    (out / "dashboard.html").write_text(dashboard.render(month))
    L = ["# Results", "", "All utterances are synthetic. `test_seen` uses phrasing templates the model trained on (new slot values, typos); "
         "`test_unseen` uses 2 held-out phrasing templates per intent, which is the honest number.", "",
         "## Intent classification", "", "| split | n | accuracy | macro-F1 |", "|---|---|---|---|"]
    for k, v in nlu.items():
        L.append(f"| {k} | {v['n']} | {v['accuracy']} | {v['macro_f1']} |")
    L += ["", "Most frequent confusions on unseen phrasing: " + "; ".join(f"{c['gold']} -> {c['pred']} ({c['n']})" for c in nlu["test_unseen"]["top_confusions"]), "",
          "Confidence threshold on unseen phrasing (below the threshold the bot asks to rephrase, then hands over):", "",
          "| threshold | share answered | accuracy when answered |", "|---|---|---|"]
    for s in nlu["test_unseen"]["confidence_sweep"]:
        L.append(f"| {s['threshold']} | {s['coverage']} | {s['accuracy_when_answered']} |")
    L += ["", "## Scripted-user conversations (slot answers from ground truth, self-service success by a fixed probability)", "",
          "| phrasing | n | correct outcome | avg turns | p95 turn latency |", "|---|---|---|---|---|"]
    for k, v in conv.items():
        L.append(f"| {k} | {v['n']} | {v['correct_outcome']} | {v['avg_turns']} | {v['p95_turn_ms']} ms |")
    L += ["", "Correct outcome = right deflection / handover / status answer, or a ticket in the right queue, or a self-service resolution for an intent that has an article. "
          "Per intent (unseen phrasing): " + ", ".join(f"{i} {v}" for i, v in conv["unseen_phrasing"]["by_intent"].items()), "",
          "## Simulated month (1 500 conversations)", "", month["assumptions"], "",
          f"Containment {month['containment_rate']:.1%}, self-service resolution {month['self_service_resolution_rate']:.1%}, handover {month['handover_rate']:.1%}, "
          f"tickets {month['tickets']['total']}, SLA breach {month['sla']['breach_rate']:.1%}. See `results/dashboard.html`."]
    (out / "REPORT.md").write_text("\n".join(L) + "\n")
    print("\n".join(L[:30]))


if __name__ == "__main__":
    main()
