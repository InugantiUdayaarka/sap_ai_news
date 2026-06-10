"""
agents/ai_news_agent.py
========================
AI NEWS AGENT — true ReAct agent.

The agent:
  - Decides WHAT to search for (no external queries, no hardcoded topics)
  - Uses GPT-4o built-in web_search_preview tool via SAP AI Core
  - Searches multiple angles until it has 5+ solid enterprise AI items
  - Extracts and structures the final items

No DuckDuckGo. No hardcoded topics. No rotation wheels.
GPT-4o searches the live web and decides what matters this week.
"""

import json
import re

from tools.llm import call_llm_with_search, call_llm
from tools.tracer import RunTracer

SYSTEM = """You are an AI research agent. Your job is to find the most
significant AI developments this week that are relevant to an enterprise
SAP audience — BTP developers, HANA engineers, integration specialists,
AI/ML developers, process automation developers, architects, functional
consultants, and business leaders working across the full SAP stack.

You have web search capability built in. Use it freely.
You decide what to search for. You decide when you have enough.
Search multiple angles. Be specific. Prefer enterprise relevance.

Prefer:
  - Specific model releases, framework updates, benchmark breakthroughs
  - Enterprise AI deployment patterns and architectural insights
  - AI techniques newly applicable to enterprise business workflows
  - Anything that changes how SAP-adjacent enterprise software is built

Avoid:
  - Consumer AI / social media stories
  - Pure academic research with no near-term enterprise applicability
  - Generic "AI is growing" trend articles

When searching output:
  THOUGHT: [what you're looking for and why]
  SEARCH: [your specific query]

When done:
  THOUGHT: I have enough solid enterprise-relevant AI items.
  DONE
"""


def _extract_items(summaries: list[str]) -> list[dict]:
    """Extract structured AI news items from accumulated search summaries."""
    if not summaries:
        return []
    combined = "\n\n---\n\n".join(summaries)
    prompt = f"""Extract the 5-7 most significant AI developments for an
enterprise SAP audience from the content below.

For each item return:
  - title: short descriptive title
  - capability: specific AI capability (e.g. agentic AI, RAG, multimodal,
    fine-tuning, vector search, LLM inference optimization, RL, NLP)
  - model_or_framework: specific model/framework name if mentioned
  - mechanism: how it works technically (1-2 sentences)
  - enterprise_relevance: which enterprise use cases this impacts
  - maturity: research / experimental / production-ready
  - pricing_connection: any link to pricing/revenue/margins, else null

Return ONLY JSON: {{"items": [...]}}
No preamble. Only JSON.

CONTENT:
{combined[:10000]}
"""
    resp = call_llm(
        messages=[{"role": "user", "content": prompt}],
        max_tokens=2000, temperature=0.2, label="ai_extract"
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


def run(tracer: RunTracer) -> list[dict]:
    """
    Run AI News Agent.
    Uses GPT-4o web search natively via SAP AI Core.
    Returns list of structured AI news items.
    """
    span = tracer.span("ai_news_agent")

    messages = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": (
            "Find the most significant AI developments this week for an "
            "enterprise SAP audience. Use your web search capability to "
            "find current news. Search multiple angles. "
            "Output DONE when you have 5+ solid items.\n\n"
            "Format:\n"
            "THOUGHT: [reasoning]\n"
            "SEARCH: [your query]\n\n"
            "When done:\n"
            "THOUGHT: I have enough items.\n"
            "DONE"
        )},
    ]

    summaries: list[str] = []
    max_steps = 8

    for i in range(max_steps):
        resp = call_llm_with_search(
            messages=messages, max_tokens=1000,
            temperature=0.7, label=f"ai_step_{i}"
        )
        messages.append({"role": "assistant", "content": resp})

        if "DONE" in resp.upper():
            print(f"[AI Agent] Done — {i+1} steps, {len(summaries)} searches")
            break

        if resp and len(resp.strip()) > 100:
            summaries.append(resp)

        m = re.search(r'SEARCH:\s*(.+)', resp, re.IGNORECASE)
        if m:
            print(f"[AI Agent] Searched: {m.group(1).strip()[:70]}")

        messages.append({"role": "user", "content": (
            f"{len(summaries)} result(s) so far. "
            "Continue searching different angles, or DONE if enough."
        )})

    items = _extract_items(summaries)
    print(f"[AI Agent] Extracted {len(items)} AI items")
    tracer.end_span(span, out=f"{len(items)} items",
                    meta={"steps": len(summaries), "items": len(items)})
    return items
