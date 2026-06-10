"""
agents/sap_news_agent.py
=========================
SAP NEWS AGENT — true ReAct agent.

The agent:
  - Receives AI items as context (not constraints)
  - Independently decides what SAP news to search for
  - Uses GPT-4o built-in web_search_preview tool via SAP AI Core
  - Covers the FULL SAP product landscape — no restrictions
  - Searches until it has 5+ solid SAP items

No hardcoded SAP modules. No DuckDuckGo. No rotation.
GPT-4o searches live web for current SAP news freely.
"""

import json
import re

from tools.llm import call_llm_with_search, call_llm
from tools.tracer import RunTracer

SYSTEM = """You are a SAP technology research agent. Your job is to find
the most significant SAP developments this week across the FULL SAP
product landscape — every product, every module, every technology layer.

Full scope (examples, not limits):
  Products: S/4HANA, BTP, Datasphere, SuccessFactors, Ariba, IBP,
            EWM, TM, GRC, MDG, CX/C4C, Fieldglass, Analytics Cloud,
            Integration Suite, Build, AI Core, Joule, ABAP Environment
  Layers:   Data, Integration, Process Automation, Application,
            Analytics, Platform & Development

You have web search capability built in. Use it freely.
You decide what to search for. Search multiple angles.

You will receive AI items found this week as context. Use them as
inspiration — search for SAP news that might connect to those AI
capabilities. But also search the SAP landscape broadly and independently.
The mapper+writer agent decides the best connections.

When searching:
  THOUGHT: [reasoning]
  SEARCH: [query]

When done:
  THOUGHT: I have enough solid SAP items.
  DONE
"""


def _extract_items(summaries: list[str]) -> list[dict]:
    """Extract structured SAP news items from accumulated search summaries."""
    if not summaries:
        return []
    combined = "\n\n---\n\n".join(summaries)
    prompt = f"""Extract the 5-7 most significant SAP developments for
enterprise SAP implementations from the content below.

For each item return:
  - title: short descriptive title
  - sap_product: specific SAP product and sub-component
  - module_or_area: specific module, service, or feature area
  - business_process: which business process this touches
  - update_type: new feature / enhancement / release / deprecation / roadmap
  - ai_readiness: embedded AI / AI-ready API / manual today / AI on roadmap
  - user_impact: which roles are affected and how
  - pricing_connection: any link to pricing/revenue/commercial ops, else null

Return ONLY JSON: {{"items": [...]}}
No preamble. Only JSON.

CONTENT:
{combined[:10000]}
"""
    resp = call_llm(
        messages=[{"role": "user", "content": prompt}],
        max_tokens=2000, temperature=0.2, label="sap_extract"
    )
    try:
        clean = resp.strip().strip("```json").strip("```").strip()
        return json.loads(clean).get("items", [])
    except Exception:
        m = re.search(r'\{.*\}', resp, re.DOTALL)
        if m:
            try:
                return json.loads(m.group()).get("items", [])
            except Exception:
                pass
    return []


def run(ai_items: list[dict], tracer: RunTracer) -> list[dict]:
    """
    Run SAP News Agent.
    ai_items: context from AI agent (not constraints).
    Returns list of structured SAP news items.
    """
    span = tracer.span("sap_news_agent")

    ai_summary = "\n".join(
        f"  - {item.get('title','?')}: {item.get('capability','?')}"
        for item in (ai_items or [])[:6]
    ) or "  (none found)"

    messages = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": (
            f"AI developments found this week (for context/inspiration):\n"
            f"{ai_summary}\n\n"
            "Search for the most significant SAP developments this week. "
            "Search freely across the full SAP landscape. "
            "Output DONE when you have 5+ solid items.\n\n"
            "Format:\n"
            "THOUGHT: [reasoning]\n"
            "SEARCH: [query]\n\n"
            "When done:\n"
            "THOUGHT: I have enough SAP items.\n"
            "DONE"
        )},
    ]

    summaries: list[str] = []
    max_steps = 8

    for i in range(max_steps):
        resp = call_llm_with_search(
            messages=messages, max_tokens=1000,
            temperature=0.7, label=f"sap_step_{i}"
        )
        messages.append({"role": "assistant", "content": resp})

        if "DONE" in resp.upper():
            print(f"[SAP Agent] Done — {i+1} steps, {len(summaries)} searches")
            break

        if resp and len(resp.strip()) > 100:
            summaries.append(resp)

        m = re.search(r'SEARCH:\s*(.+)', resp, re.IGNORECASE)
        if m:
            print(f"[SAP Agent] Searched: {m.group(1).strip()[:70]}")

        messages.append({"role": "user", "content": (
            f"{len(summaries)} result(s). "
            "Continue or DONE."
        )})

    items = _extract_items(summaries)
    print(f"[SAP Agent] Extracted {len(items)} SAP items")
    tracer.end_span(span, out=f"{len(items)} items",
                    meta={"steps": len(summaries), "items": len(items)})
    return items
