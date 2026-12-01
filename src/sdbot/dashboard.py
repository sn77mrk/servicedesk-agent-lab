"""Static HTML dashboard from the analytics dict (inline SVG, no external libraries)."""
from __future__ import annotations

import html
from typing import Any


def bars(title: str, data: dict[str, float], fmt: str = "{:.0f}", width: int = 520) -> str:
    if not data:
        return ""
    mx = max(data.values()) or 1
    rows = []
    for i, (k, v) in enumerate(data.items()):
        w = int((width - 190) * v / mx)
        y = 8 + i * 24
        rows.append(f'<text x="0" y="{y + 13}" font-size="12">{html.escape(str(k))}</text>'
                    f'<rect x="150" y="{y}" width="{w}" height="16" fill="#3b6ea8"/>'
                    f'<text x="{154 + w}" y="{y + 13}" font-size="12">{fmt.format(v)}</text>')
    h = 16 + 24 * len(data)
    return f'<h3>{html.escape(title)}</h3><svg width="{width}" height="{h}" role="img" aria-label="{html.escape(title)}">{"".join(rows)}</svg>'


def render(m: dict[str, Any]) -> str:
    kp = [("Containment", m["containment_rate"]), ("Self-service resolved", m["self_service_resolution_rate"]),
          ("Handover", m["handover_rate"]), ("SLA breach (simulated)", m["sla"]["breach_rate"])]
    cards = "".join(f'<div class="c"><b>{v:.1%}</b><span>{html.escape(k)}</span></div>' for k, v in kp)
    daily = {k[5:]: v for k, v in m["daily_volume"].items()}
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Service desk bot dashboard</title>
<style>body{{font-family:system-ui,sans-serif;margin:24px;max-width:760px}}.k{{display:flex;gap:12px;flex-wrap:wrap}}
.c{{border:1px solid #ccd;border-radius:8px;padding:10px 14px;min-width:130px}}.c b{{font-size:22px;display:block}}.c span{{font-size:12px;color:#555}}
.n{{background:#fff7e0;border:1px solid #e6cf8a;padding:8px 12px;border-radius:6px;font-size:13px}}</style></head><body>
<h1>Service desk bot: simulated month</h1><p class="n">{html.escape(m['assumptions'])}</p>
<div class="k">{cards}</div>
{bars('Conversations per day (weekdays)', daily)}
{bars('Conversation outcomes', m['outcomes'])}
{bars('Tickets by queue', m['tickets']['by_queue'])}
{bars('Tickets by priority', m['tickets']['by_priority'])}
{bars('SLA breach rate by priority (simulated resolution times)', m['sla']['by_priority'], '{:.0%}')}
{bars('Handover reasons', m['handover_reasons'])}
</body></html>"""
