"""
agents/mapper_writer_agent.py
==============================
MAPPER + WRITER + REFLECTOR AGENT — single unified ReAct agent.

Why one agent for all three responsibilities:
  The agent that mapped the AI×SAP pair, reasoned about the gap,
  and wrote the article has FULL CONTEXT. It knows exactly what
  it was trying to achieve, what the audience needs, and what
  the integration story is. A separate reflector would need all
  of this re-explained. The writer is the best reviewer of its
  own work — it reads what it wrote, reflects critically on whether
  it actually achieved the goal, and fixes its own gaps in the
  same reasoning thread with no context loss.

ReAct loop flow:
  1. map_pairs      → reason about every AI×SAP combination
  2. write_article  → write full article for winning pair
  3. validate_article → structural check (all sections present?)
  4. fix_section    → targeted fix for any missing section
  5. reflect_on_article → deep quality reflection against 5 gates
  6. fix_issue      → targeted fix for any quality gap found
  7. DONE           → article is complete, validated, and reflected

Quality gates the agent reflects against:
  1. Does AI solve a REAL, SPECIFIC, PAINFUL gap in that SAP area?
     (not "AI can be added" — a concrete problem costing time/money)
  2. Is the implementation actually buildable in SAP today?
     (real BAdI/OData/BTP service — not theoretical)
  3. Is it relevant to THIS company's SAP landscape?
     (pricing solution company — does this genuinely help them?)
  4. Does it simplify real work vs non-AI approach?
     (quantifiable: time saved, errors reduced, output improved)
  5. Is every audience section genuinely useful?
     (technical section deep enough? business section jargon-free?)

Tools:
  map_pairs(ai_items, sap_items, recent_topics)
  write_article(winning_pair_details)
  validate_article(article)
  fix_section(article, section_name)
  reflect_on_article(article, winning_pair_context)
  fix_issue(article, issue_description)
"""

import json
import re

from tools.llm import call_llm
from tools.tracer import RunTracer
from tools.validator import check, REQUIRED


# ═══════════════════════════════════════════════════════════════════
# TOOLS
# ═══════════════════════════════════════════════════════════════════

def _tool_map_pairs(
    ai_items:      list[dict],
    sap_items:     list[dict],
    recent_topics: list[str],
) -> str:
    """
    Score every AI×SAP pair with explicit per-dimension reasoning.
    Returns ranked JSON string with the winning pair and runners-up.
    """
    recent_str = (
        "\n".join(f"  - {t}" for t in recent_topics)
        if recent_topics else "  (none yet)"
    )
    prompt = f"""Evaluate every possible AI + SAP integration pair.
Your job is to find which pair tells the strongest enterprise story
this week — where AI genuinely closes a real, painful gap in SAP.

RECENT TOPICS TO AVOID (don't repeat these):
{recent_str}

AI ITEMS THIS WEEK:
{json.dumps(ai_items, indent=2)[:4000]}

SAP ITEMS THIS WEEK:
{json.dumps(sap_items, indent=2)[:4000]}

For each viable pair reason through ALL of these:
  1. REAL GAP: Does AI close a SPECIFIC, PAINFUL problem in that SAP area?
     Not "AI can be added to SAP" — a concrete gap that costs people
     real time, money, or quality every day. What is the problem exactly?
  2. BUILDABLE: Is there a specific, real technical integration path?
     Name the exact BAdI / OData service / event / BTP service involved.
  3. FRESH: Not covered in recent topics above?
  4. BREADTH: Can it serve technical people (60-65%) AND functional
     consultants AND business heads? Does it have depth for architects
     AND plain-language impact for managers?
  5. PRICING BONUS: Does it naturally relate to pricing, revenue,
     margins, or commercial operations? (bonus if yes, never forced)

Score each viable pair (1-10 per dimension):
  gap_relevance:    AI solves a genuine, painful SAP gap
  technical_depth:  Specific, real, buildable integration exists
  audience_breadth: Serves technical + functional + business readers
  novelty:          Fresh vs recent topics
  actionability:    Readers can act on this this week
  enterprise_value: Real measurable business impact at enterprise scale

Return ONLY JSON:
{{
  "ranked_pairs": [
    {{
      "rank": 1,
      "ai_index": 0,
      "sap_index": 3,
      "ai_title": "...",
      "sap_title": "...",
      "total_score": 54,
      "scores": {{
        "gap_relevance": 9, "technical_depth": 9,
        "audience_breadth": 9, "novelty": 9,
        "actionability": 9, "enterprise_value": 9
      }},
      "the_gap": "specific painful problem in SAP this AI closes",
      "integration_hook": "exact BAdI / OData service / event / API name",
      "why_strongest": "2-3 sentences why this pair tells the best story",
      "has_pricing_angle": true,
      "pricing_detail": "how pricing/revenue is affected, or empty string"
    }}
  ]
}}"""
    resp = call_llm(
        messages=[{"role": "user", "content": prompt}],
        max_tokens=2000, temperature=0.2, label="map_pairs"
    )
    try:
        clean  = resp.strip().strip("```json").strip("```").strip()
        parsed = json.loads(clean)
        pairs  = parsed.get("ranked_pairs", [])
        if pairs:
            w = pairs[0]
            print(f"[MapTool] #1: {w.get('ai_title','?')} × "
                  f"{w.get('sap_title','?')} "
                  f"score={w.get('total_score','?')}")
            print(f"[MapTool] Gap: {w.get('the_gap','?')[:80]}")
        return json.dumps(parsed, indent=2)
    except Exception as e:
        m = re.search(r'\{.*\}', resp, re.DOTALL)
        return (m.group() if m else
                json.dumps({"ranked_pairs": [], "error": str(e)}))


def _tool_write_article(
    ai_item:          dict,
    sap_item:         dict,
    the_gap:          str,
    integration_hook: str,
    has_pricing:      bool,
    pricing_detail:   str,
) -> str:
    """
    Write the complete article for the winning pair.
    All 13 sections required.
    """
    pricing_note = ""
    if has_pricing and pricing_detail:
        pricing_note = (
            f"\nPRICING ANGLE (include naturally if it fits, never forced):\n"
            f"  {pricing_detail}\n"
        )
    prompt = f"""Write the complete weekly SAP × AI enterprise brief.

WINNING PAIR:
AI  : {ai_item.get('title')} | {ai_item.get('capability')}
      Model/Framework: {ai_item.get('model_or_framework', 'not specified')}
      Mechanism: {ai_item.get('mechanism')}
      Enterprise impact: {ai_item.get('enterprise_relevance')}
      Maturity: {ai_item.get('maturity')}

SAP : {sap_item.get('title')} | {sap_item.get('sap_product')}
      Module/Area: {sap_item.get('module_or_area')}
      Process: {sap_item.get('business_process')}
      AI readiness: {sap_item.get('ai_readiness')}
      User impact: {sap_item.get('user_impact')}

THE GAP AI CLOSES: {the_gap}
INTEGRATION HOOK:  {integration_hook}
{pricing_note}

AUDIENCE (write for ALL of these):
  Primary 60-65%: BTP devs, HANA/Datasphere engineers, integration
    specialists, AI/ML devs, process automation devs, architects
  Secondary: functional consultants, business analysts, project leads
  Also: managers, non-technical heads, freshers/juniors

WRITING RULES — no exceptions:
  - Peer-to-peer voice. You are one of them.
  - Technically precise: real SAP object names, BAdI names, OData service
    names, CDS view names, BTP service names, t-codes, table names.
  - Zero filler. Every sentence earns its place.
  - No marketing language. No "AI is transforming enterprise."
  - No "In conclusion" or "In summary" phrases.
  - Pricing mentioned only if natural — never forced.
  - Before/after numbers must be realistic, not vendor marketing.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
WRITE ALL 13 SECTIONS. DO NOT SKIP ANY.
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

💡 THE INSIGHT
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
One sharp sentence. The most valuable thought in this article.
Not a headline. Not "this week X happened."
The idea worth knowing, stated as directly as possible.
Example style: "The reason most SAP AI pilots fail isn't the model —
it's that the underlying SAP data hasn't been cleaned since migration."

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
S1 — THE BIG PICTURE
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
WHAT IS THE SAP TOPIC?
  Product/module/area. What it does. Why it matters in enterprise SAP.
  Written so someone unfamiliar with this area understands it after reading.

WHAT IS THE AI TOPIC?
  Specific capability — not just "AI."
  Model type, framework, what it actually does.
  Plain English first, then technical depth.

THE GAP:
  What specific problem exists in this SAP area TODAY without AI?
  Make the reader feel the pain. Concrete scenario or numbers.
  This is the most important paragraph — if readers don't feel the pain,
  they won't care about the solution.

ONE-LINE VERDICT:
  Production-ready now / Pilot stage / Design for it now. No ambiguity.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
S2 — HOW AI MEETS THE SAP GAP
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Numbered integration steps (concrete, whiteboard-level detail):
  1. What triggers the process in SAP
  2. Where AI intercepts (exact BAdI / user exit / event trigger / API)
  3. What SAP data AI consumes (real table/field/service names)
  4. What the AI model does with it
  5. What it returns to SAP
  6. How SAP uses the AI output (update / workflow / alert / posting)
  7. What the end user sees differently

ARCHITECTURE PATTERN:
  Synchronous / Asynchronous / Event-driven.
  Why this specific pattern fits this use case.

INTEGRATION TOUCHPOINTS:
  Name real SAP objects — BAdI name, OData service name, CDS view,
  BTP service name, iFlow pattern, HANA procedure, CAP entity,
  API endpoint — whatever is specifically relevant.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
S3 — IMPLEMENTATION
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
WHAT YOU NEED:
  SAP components, BTP services, AI framework,
  required authorizations, system version requirements.

KEY CODE OR CONFIG PATTERN:
  Write a REAL, RUNNABLE pattern — not pseudocode.
  Choose the most relevant format:
    ABAP BAdI skeleton / CAP service handler /
    Python AI Core call / iFlow pattern description /
    HANA SQL / CDS view definition / Datasphere flow /
    Build Process Automation rule
  Include inline comments explaining SAP-specific decisions.
  If ABAP: include the interface method signature.
  If Python: include the exact AI Core API call.

BTP SETUP:
  Specific BTP services needed, service plan tiers,
  subaccount configuration steps.

EXISTING CONFIG CHANGES:
  What to update, what to retire, what stays the same.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
S4 — WHAT IT CHANGES
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
BEFORE vs AFTER — specific, not generic:
  Before: [specific painful manual process or limitation]
  After:  [specific automated outcome with realistic metrics]

  (Repeat for 2-3 concrete examples)

WHAT COMPLETELY DISAPPEARS:
  Specific manual steps, Excel bridges, workarounds that vanish.

WHAT BECOMES NEWLY POSSIBLE:
  Capabilities that simply did not exist in SAP without this AI.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
S5 — WATCH OUT
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
3 pitfalls SPECIFIC to this SAP area — not generic AI warnings.
Things that silently break AI integrations in this context.
Name the specific SAP tables, configs, or behaviors involved.

DATA QUALITY LANDMINES:
  Specific dirty data patterns in the relevant SAP tables
  that will skew AI results if not addressed first.

CHANGE MANAGEMENT REALITY:
  Who in the org typically resists this change and why.
  One concrete suggestion for handling adoption.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
S6 — TRY IT NOW
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
5 steps executable TODAY in a sandbox or dev system.
Real transaction codes / BTP cockpit paths / API endpoints.
What to expect at each step.
What to check if a step fails.
Required access level: sandbox or dev.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
S7 — THE NON-OBVIOUS INSIGHT
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
One insight NOT in any SAP blog or press release.
A second-order effect nobody is currently discussing.
An architectural implication or risk to design around NOW.
What this means specifically for companies building SAP solutions.
This is the section senior architects screenshot and share.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
🔧 FOR TECHNICAL PEOPLE
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Written for: BTP developers, HANA/Datasphere engineers, integration
specialists, AI/ML developers, process automation developers,
senior architects. These are 60-65% of readers — give them depth.

WHAT THIS MEANS FOR YOUR WORK:
  How does this change what you build day to day?
  What new capability does this unlock?
  What current work becomes easier, faster, or obsolete?

THE TECHNICAL OPPORTUNITY:
  What can you build NOW that you couldn't before?
  Which current project or sprint ticket could use this?

YOUR ACTION THIS WEEK:
  One specific, executable step with real tool/service/path/command.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
💼 FOR FUNCTIONAL PEOPLE
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Written for: functional consultants, business analysts,
module SMEs, project leads.

WHAT CHANGES IN YOUR PROCESSES:
  Which transaction or workflow looks different?
  What manual step disappears entirely?
  What new exception, alert, or output do you need to handle?

WHAT TO KNOW WITHOUT BUILDING IT:
  How to configure, test, validate, and support this.
  What questions to ask the technical team.

YOUR ACTION THIS WEEK:
  One specific config step, process review, or doc to read.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
📊 BUSINESS IMPACT
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Written for: managers, heads, non-technical leads.
NO technical terms. NO SAP jargon whatsoever.

THE OUTCOME IN ONE PARAGRAPH:
  Plain language. What business problem disappears?
  What result does the company get?

THE NUMBERS (realistic ranges — not vendor marketing):
  ┌───────────────────────────────┬──────────────┬────────────────┐
  │ Activity                      │ Without AI   │ With AI        │
  ├───────────────────────────────┼──────────────┼────────────────┤
  │ [specific business activity]  │ [metric]     │ [metric]       │
  │ [specific business activity]  │ [metric]     │ [metric]       │
  │ [specific business activity]  │ [metric]     │ [metric]       │
  └───────────────────────────────┴──────────────┴────────────────┘

THE DECISION:
  Should we invest? One honest answer covering:
  what it takes (time, people, rough cost range),
  and what happens in 12 months if competitors do this and we don't.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
📚 GLOSSARY
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
For freshers and non-technical readers.
5-6 key terms from this article.

Format for each term:
  TERM NAME
  Plain English: [one sentence anyone can understand]
  Analogy: [a real-world comparison that makes it click instantly]

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
📌 RESOURCES
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
4-6 specific, real resources labelled by who they're for.
Mix of: SAP Help Portal (specific page), SAP Discovery Center
missions, SAP Community blogs, AI framework docs, GitHub SAP-samples.

Format:
  [Audience] Resource Name — URL or navigation path"""
    return call_llm(
        messages=[{"role": "user", "content": prompt}],
        max_tokens=7000, temperature=0.7, label="write_article"
    )


def _tool_validate_article(article: str) -> str:
    """
    Structural check. Returns 'VALID' or 'MISSING: section1, section2...'
    The agent reads this result and decides what action to take.
    """
    ok, missing = check(article)
    return "VALID" if ok else f"MISSING: {', '.join(missing)}"


def _tool_fix_section(
    article:      str,
    section_name: str,
    ai_item:      dict,
    sap_item:     dict,
    the_gap:      str,
) -> str:
    """
    Add one specific missing section to the existing article.
    Returns the complete updated article.
    The agent calls this with full context — no cold retry.
    """
    section_instructions = {
        "THE INSIGHT": (
            "One sharp sentence — the most valuable thought in this article. "
            "Not a headline. The idea worth knowing, stated clearly."
        ),
        "THE BIG PICTURE": (
            "Cover: what the SAP topic is, what the AI topic is, "
            "the specific gap AI closes (make reader feel the pain), "
            "and a one-line readiness verdict."
        ),
        "HOW AI MEETS THE SAP GAP": (
            "7 numbered integration steps, architecture pattern "
            "(sync/async/event), and real SAP object names."
        ),
        "IMPLEMENTATION": (
            "What you need, a real runnable code/config pattern, "
            "BTP setup steps, and existing config changes."
        ),
        "WHAT IT CHANGES": (
            "Specific before/after comparisons with realistic numbers, "
            "what disappears completely, what becomes newly possible."
        ),
        "WATCH OUT": (
            "3 SAP-specific pitfalls (name SAP tables/configs), "
            "data quality landmines, change management reality."
        ),
        "TRY IT NOW": (
            "5 executable steps with real t-codes, BTP paths, "
            "API endpoints. Expected result per step."
        ),
        "THE NON-OBVIOUS INSIGHT": (
            "One insight not in any SAP blog. Second-order effect. "
            "Architectural decision to make now."
        ),
        "FOR TECHNICAL PEOPLE": (
            "What changes for BTP/HANA/integration/AI/automation devs. "
            "The technical opportunity. One specific action this week."
        ),
        "FOR FUNCTIONAL PEOPLE": (
            "Process changes for consultants/analysts. "
            "What to know without building. One specific action."
        ),
        "BUSINESS IMPACT": (
            "Plain language outcome (no jargon). "
            "Realistic numbers table. Investment decision."
        ),
        "GLOSSARY": (
            "5-6 key terms from this article. "
            "Each: plain English sentence + real-world analogy."
        ),
        "RESOURCES": (
            "4-6 specific resources labelled by audience. "
            "SAP Help Portal, Discovery Center, Community, AI docs."
        ),
    }
    instruction = section_instructions.get(
        section_name,
        f"Write the '{section_name}' section completely."
    )
    prompt = f"""The article below is missing the '{section_name}' section.
Add it and return the COMPLETE updated article.
Do not modify any existing sections.

CONTEXT FOR MISSING SECTION:
  AI topic:  {ai_item.get('title')} — {ai_item.get('capability')}
  SAP topic: {sap_item.get('title')} — {sap_item.get('module_or_area')}
  Gap:       {the_gap}

WHAT TO WRITE: {instruction}

EXISTING ARTICLE (add the missing section in its correct position):
{article}"""
    updated = call_llm(
        messages=[{"role": "user", "content": prompt}],
        max_tokens=7000, temperature=0.6,
        label=f"fix_{section_name.lower().replace(' ', '_')[:20]}"
    )
    print(f"[FixTool] Added: {section_name}")
    return updated


def _tool_reflect_on_article(
    article:   str,
    ai_item:   dict,
    sap_item:  dict,
    the_gap:   str,
) -> str:
    """
    Deep quality reflection. The agent reads the full article it wrote
    and evaluates it honestly against 5 quality gates.

    This is NOT a structural check — it's a content quality review.
    Returns a JSON string with reflection results and specific issues found.

    The agent that wrote the article does this reflection — it has full
    context of what it was trying to achieve and can evaluate honestly
    whether it succeeded.
    """
    prompt = f"""You wrote this article. Now read it critically and reflect
on whether it actually achieves its goals.

WHAT YOU WERE TRYING TO DO:
  AI topic:          {ai_item.get('title')} — {ai_item.get('capability')}
  SAP topic:         {sap_item.get('title')} — {sap_item.get('module_or_area')}
  The gap to close:  {the_gap}
  Audience:          Pricing solution company employees — BTP devs,
                     HANA engineers, integration specialists, AI/ML devs,
                     process automation devs, architects (60-65%),
                     functional consultants, managers, heads, freshers

Read the article below. Then evaluate honestly against these 5 gates:

GATE 1 — REAL GAP:
  Does the article convincingly show that AI closes a SPECIFIC, PAINFUL
  problem in this SAP area? Does the reader feel the pain before the solution?
  Or is it generic "AI improves SAP" language?

GATE 2 — BUILDABLE TODAY:
  Is the implementation section actually buildable in SAP today?
  Are the SAP object names (BAdI, OData, BTP service) real and correct?
  Are the code patterns real and runnable — not pseudocode?
  Would a senior BTP developer be able to start from this?

GATE 3 — COMPANY RELEVANCE:
  Is this relevant to a pricing solution company's SAP landscape?
  Does it help their employees — who build pricing solutions on SAP —
  in their actual daily work? Or is it too generic/unrelated?

GATE 4 — SIMPLIFIES WORK:
  Does the article clearly show how this SIMPLIFIES REAL WORK
  compared to not using AI? Are the before/after comparisons
  specific and believable? Would someone reading this think
  "yes, this would actually save us time/effort/errors"?

GATE 5 — AUDIENCE SECTIONS USEFUL:
  - FOR TECHNICAL PEOPLE: deep enough for a senior architect?
    Does it have a real technical opportunity they can act on?
  - FOR FUNCTIONAL PEOPLE: useful for a consultant without
    technical background?
  - BUSINESS IMPACT: completely jargon-free? Would a non-technical
    head understand the ROI?
  - GLOSSARY: sufficient for a fresher joining the company?

Return ONLY JSON:
{{
  "overall_quality": "HIGH" | "MEDIUM" | "NEEDS_FIXES",
  "gate_results": {{
    "real_gap":         {{"pass": true/false, "comment": "..."}},
    "buildable_today":  {{"pass": true/false, "comment": "..."}},
    "company_relevance":{{"pass": true/false, "comment": "..."}},
    "simplifies_work":  {{"pass": true/false, "comment": "..."}},
    "audience_sections":{{"pass": true/false, "comment": "..."}}
  }},
  "issues": [
    {{
      "section": "section name or 'OVERALL'",
      "issue": "specific description of what is wrong or weak",
      "fix": "specific instruction for how to fix it"
    }}
  ],
  "strengths": ["what the article does well — be specific"],
  "ready_to_publish": true/false
}}

ARTICLE TO REFLECT ON:
{article[:12000]}
"""
    resp = call_llm(
        messages=[{"role": "user", "content": prompt}],
        max_tokens=2000, temperature=0.3, label="reflect"
    )
    try:
        clean = resp.strip().strip("```json").strip("```").strip()
        result = json.loads(clean)
        quality = result.get("overall_quality", "?")
        issues  = result.get("issues", [])
        ready   = result.get("ready_to_publish", False)
        print(f"[ReflectTool] Quality: {quality} | "
              f"Issues: {len(issues)} | Ready: {ready}")
        for g, v in result.get("gate_results", {}).items():
            status = "✅" if v.get("pass") else "❌"
            print(f"  {status} {g}: {v.get('comment','')[:60]}")
        return json.dumps(result, indent=2)
    except Exception as e:
        m = re.search(r'\{.*\}', resp, re.DOTALL)
        return (m.group() if m else
                json.dumps({"overall_quality": "NEEDS_FIXES",
                            "issues": [], "ready_to_publish": False,
                            "error": str(e)}))


def _tool_fix_issue(
    article:     str,
    issue:       str,
    fix:         str,
    section:     str,
    ai_item:     dict,
    sap_item:    dict,
    the_gap:     str,
) -> str:
    """
    Fix one specific quality issue identified by reflect_on_article.
    Returns the complete updated article.
    The agent calls this with the exact issue and fix instruction
    from its own reflection — full context preserved.
    """
    prompt = f"""You wrote this article. Your reflection identified a quality issue.
Fix it and return the COMPLETE updated article.

CONTEXT:
  AI topic:  {ai_item.get('title')} — {ai_item.get('capability')}
  SAP topic: {sap_item.get('title')} — {sap_item.get('module_or_area')}
  Gap:       {the_gap}

ISSUE IN SECTION: {section}
WHAT'S WRONG: {issue}
HOW TO FIX IT: {fix}

Instructions:
  - Fix ONLY the identified issue in the specified section
  - Do not change sections that are working well
  - The fix should be specific and targeted
  - Maintain the peer-to-peer, technically precise voice throughout

FULL ARTICLE (update the specific section):
{article}"""
    updated = call_llm(
        messages=[{"role": "user", "content": prompt}],
        max_tokens=7000, temperature=0.6,
        label=f"fix_issue_{section.lower()[:20].replace(' ', '_')}"
    )
    print(f"[FixIssueTool] Fixed issue in: {section}")
    return updated


# ═══════════════════════════════════════════════════════════════════
# REACT AGENT SYSTEM PROMPT
# ═══════════════════════════════════════════════════════════════════

SYSTEM = """You are a principal SAP enterprise architect and technical writer
with 20+ years across the full SAP stack.

Your job this session: map AI capabilities to SAP integration opportunities,
select the best pair, write a complete article, validate it structurally,
reflect on its quality critically, fix any issues you find, and only then
declare it done.

You are the writer AND the reviewer. You know exactly what you were trying to
achieve — use that to evaluate your own work honestly. Do not declare
something done if you would not stake your professional reputation on it.

TOOLS AVAILABLE:
  map_pairs
    → Score all AI×SAP pairs. Use this first.

  write_article
    → Write the full article for the winning pair.

  validate_article
    → Check all 13 sections are structurally present.
    → Returns VALID or MISSING: section1, section2...
    → Use this after writing.

  fix_section
    → Add one specific missing section with full context.
    → Use this for each section reported missing by validate_article.

  reflect_on_article
    → Read the article you wrote and evaluate it critically against
      5 quality gates: real gap, buildable, company relevance,
      simplifies work, audience sections useful.
    → Returns quality rating, gate results, specific issues, and
      whether it's ready to publish.
    → Use this after all sections are structurally present.

  fix_issue
    → Fix one specific quality issue found by reflect_on_article.
    → Use this for each issue where ready_to_publish is false.

REASONING FORMAT — use this exact format every step:
  THOUGHT: [your reasoning — what you know, what you're deciding, why]
  ACTION: tool_name
  INPUT: {"key": "value"}

After observing the tool result:
  OBSERVE: [what you learned and what to do next]

When the article is structurally complete AND reflection says
ready_to_publish is true:
  THOUGHT: Article is complete, validated, and quality-checked.
  DONE

IMPORTANT: reflect_on_article must be called at least once.
Do not output DONE without calling reflect_on_article first."""


# ═══════════════════════════════════════════════════════════════════
# ACTION PARSER
# ═══════════════════════════════════════════════════════════════════

def _parse_action(text: str) -> tuple[str | None, dict]:
    """Parse ACTION and INPUT from agent response."""
    am = re.search(r'ACTION:\s*(\w+)', text, re.IGNORECASE)
    im = re.search(r'INPUT:\s*(\{.*?\})', text, re.IGNORECASE | re.DOTALL)
    if not am:
        return None, {}
    action = am.group(1).strip().lower()
    inputs = {}
    if im:
        try:
            inputs = json.loads(im.group(1))
        except Exception:
            pass
    return action, inputs


# ═══════════════════════════════════════════════════════════════════
# MAIN AGENT LOOP
# ═══════════════════════════════════════════════════════════════════

def run(
    ai_items:      list[dict],
    sap_items:     list[dict],
    recent_topics: list[str],
    tracer:        RunTracer,
) -> dict:
    """
    Run Mapper + Writer + Reflector ReAct Agent.

    Single continuous reasoning thread:
      map → score → write → validate → fix structure
      → reflect → fix quality → reflect again → DONE

    Returns: {article, ai_item, sap_item, score, has_pricing}
    """
    span = tracer.span("mapper_writer_reflector")

    # ── Fallbacks if news agents returned nothing ─────────────────
    if not ai_items:
        ai_items = [{
            "title": "LLM-based enterprise knowledge retrieval",
            "capability": "Retrieval-Augmented Generation (RAG)",
            "model_or_framework": "GPT-4o via SAP AI Core",
            "mechanism": "Semantic search over enterprise documents with LLM synthesis",
            "enterprise_relevance": "knowledge management, decision support, self-service",
            "maturity": "production-ready",
            "pricing_connection": None,
        }]
    if not sap_items:
        sap_items = [{
            "title": "SAP BTP AI Core Generative AI Hub",
            "sap_product": "SAP BTP AI Core",
            "module_or_area": "Generative AI Hub / Foundation Model Access",
            "business_process": "Enterprise AI model deployment and operations",
            "update_type": "enhancement",
            "ai_readiness": "embedded AI",
            "user_impact": "developers and architects building AI-powered SAP extensions",
            "pricing_connection": None,
        }]

    # ── Agent state ───────────────────────────────────────────────
    state = {
        "winning_ai":       None,
        "winning_sap":      None,
        "the_gap":          "",
        "integration_hook": "",
        "has_pricing":      False,
        "pricing_detail":   "",
        "score":            0.0,
        "article":          "",
        "reflected":        False,
        "ready_to_publish": False,
    }

    # ── Initial prompt ────────────────────────────────────────────
    messages = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": (
            f"AI items found this week:\n"
            f"{json.dumps(ai_items, indent=2)[:3000]}\n\n"
            f"SAP items found this week:\n"
            f"{json.dumps(sap_items, indent=2)[:3000]}\n\n"
            f"Recent topics to avoid:\n"
            + ("\n".join(f"  - {t}" for t in recent_topics)
               if recent_topics else "  (none yet)")
            + "\n\nStart with map_pairs to find the best AI×SAP pair."
        )},
    ]

    max_iterations = 25  # map(1) + write(1) + validate(1) + fixes(5)
                         # + reflect(1) + quality_fixes(3) + reflect(1)
                         # + buffer = well within 25

    for i in range(max_iterations):
        resp = call_llm(
            messages=messages, max_tokens=1500,
            temperature=0.5, label=f"mw_step_{i}"
        )
        messages.append({"role": "assistant", "content": resp})

        # ── Extract and print THOUGHT ─────────────────────────────
        thought = re.search(
            r'THOUGHT:\s*(.+?)(?=ACTION:|OBSERVE:|DONE|$)',
            resp, re.IGNORECASE | re.DOTALL
        )
        if thought:
            print(f"\n[MW Step {i+1}] THOUGHT: "
                  f"{thought.group(1).strip()[:120]}")

        # ── Check for DONE ────────────────────────────────────────
        if "DONE" in resp.upper() and state["article"]:
            if state["reflected"]:
                print(f"\n[MW] ✅ DONE after {i+1} steps | "
                      f"reflected={state['reflected']} | "
                      f"ready={state['ready_to_publish']}")
                break
            else:
                # Agent tried to finish without reflecting — redirect
                messages.append({"role": "user", "content": (
                    "You haven't called reflect_on_article yet. "
                    "Reflect on the article before declaring DONE."
                )})
                continue

        # ── Parse tool call ───────────────────────────────────────
        action, inputs = _parse_action(resp)
        if not action:
            messages.append({"role": "user", "content": (
                "Use a tool: map_pairs / write_article / "
                "validate_article / fix_section / "
                "reflect_on_article / fix_issue\n"
                "Or output DONE if article is complete and reflected."
            )})
            continue

        print(f"[MW Step {i+1}] ACTION: {action}")

        # ── Tool: map_pairs ───────────────────────────────────────
        if action == "map_pairs":
            result = _tool_map_pairs(ai_items, sap_items, recent_topics)
            state["pairs_result"] = result
            try:
                pairs = json.loads(result).get("ranked_pairs", [])
                if pairs:
                    w       = pairs[0]
                    ai_idx  = min(w.get("ai_index",  0), len(ai_items)  - 1)
                    sap_idx = min(w.get("sap_index", 0), len(sap_items) - 1)
                    state.update({
                        "winning_ai":       ai_items[ai_idx],
                        "winning_sap":      sap_items[sap_idx],
                        "the_gap":          w.get("the_gap", ""),
                        "integration_hook": w.get("integration_hook", ""),
                        "has_pricing":      w.get("has_pricing_angle", False),
                        "pricing_detail":   w.get("pricing_detail", ""),
                        "score":            float(w.get("total_score", 0)),
                    })
            except Exception:
                pass
            messages.append({"role": "user", "content": (
                f"map_pairs result:\n{result}\n\n"
                "Reason about which pair is truly strongest and why. "
                "Then write_article for the winning pair."
            )})

        # ── Tool: write_article ───────────────────────────────────
        elif action == "write_article":
            if not state["winning_ai"]:
                messages.append({"role": "user",
                                  "content": "Run map_pairs first."})
                continue
            article = _tool_write_article(
                state["winning_ai"], state["winning_sap"],
                state["the_gap"], state["integration_hook"],
                state["has_pricing"], state["pricing_detail"]
            )
            state["article"]   = article
            state["reflected"] = False  # reset — new article needs reflection
            print(f"[MW] Article written: {len(article):,} chars")
            messages.append({"role": "user", "content": (
                f"Article written ({len(article):,} chars). "
                "Now run validate_article to check structural completeness."
            )})

        # ── Tool: validate_article ────────────────────────────────
        elif action == "validate_article":
            if not state["article"]:
                messages.append({"role": "user",
                                  "content": "No article yet. Write it first."})
                continue
            result = _tool_validate_article(state["article"])
            print(f"[MW] Validation: {result}")
            if result == "VALID":
                messages.append({"role": "user", "content": (
                    "Structure VALID — all 13 sections present. "
                    "Now run reflect_on_article to check content quality."
                )})
            else:
                missing = result.replace("MISSING: ", "").split(", ")
                messages.append({"role": "user", "content": (
                    f"Structural check: {result}\n"
                    f"Fix the first missing section: {missing[0]}\n"
                    f"Use fix_section with section_name: \"{missing[0]}\""
                )})

        # ── Tool: fix_section ─────────────────────────────────────
        elif action == "fix_section":
            section = inputs.get("section_name", "")
            if not section or not state["article"]:
                messages.append({"role": "user",
                                  "content": (
                                      "Provide section_name in INPUT "
                                      "and ensure article exists."
                                  )})
                continue
            updated = _tool_fix_section(
                state["article"], section,
                state["winning_ai"]  or ai_items[0],
                state["winning_sap"] or sap_items[0],
                state["the_gap"]
            )
            state["article"]   = updated
            state["reflected"] = False
            validation = _tool_validate_article(updated)
            print(f"[MW] After fix '{section}': {validation}")
            if validation == "VALID":
                messages.append({"role": "user", "content": (
                    f"Section '{section}' added. All sections now present. "
                    "Run reflect_on_article to check content quality."
                )})
            else:
                still = validation.replace("MISSING: ", "").split(", ")
                messages.append({"role": "user", "content": (
                    f"'{section}' added. Still {validation}. "
                    f"Fix next: \"{still[0]}\""
                )})

        # ── Tool: reflect_on_article ──────────────────────────────
        elif action == "reflect_on_article":
            if not state["article"]:
                messages.append({"role": "user",
                                  "content": "No article to reflect on."})
                continue
            result = _tool_reflect_on_article(
                state["article"],
                state["winning_ai"]  or ai_items[0],
                state["winning_sap"] or sap_items[0],
                state["the_gap"]
            )
            state["reflected"] = True
            try:
                r = json.loads(result)
                state["ready_to_publish"] = r.get("ready_to_publish", False)
                issues = r.get("issues", [])
            except Exception:
                issues = []

            if state["ready_to_publish"]:
                messages.append({"role": "user", "content": (
                    f"Reflection complete. Quality: "
                    f"{json.loads(result).get('overall_quality','?')}. "
                    "Article is ready to publish. Output DONE."
                )})
            else:
                issues_str = "\n".join(
                    f"  - Section '{iss.get('section','?')}': "
                    f"{iss.get('issue','?')} → Fix: {iss.get('fix','?')}"
                    for iss in issues[:3]
                ) or "  General quality issues found."
                messages.append({"role": "user", "content": (
                    f"Reflection result:\n{result}\n\n"
                    f"Issues to fix:\n{issues_str}\n\n"
                    "Fix the first issue using fix_issue. "
                    "Use the exact issue and fix from the reflection result."
                )})

        # ── Tool: fix_issue ───────────────────────────────────────
        elif action == "fix_issue":
            issue   = inputs.get("issue", "")
            fix     = inputs.get("fix", "")
            section = inputs.get("section", "OVERALL")
            if not (issue and state["article"]):
                messages.append({"role": "user",
                                  "content": (
                                      "Provide 'issue', 'fix', 'section' "
                                      "in INPUT from the reflection result."
                                  )})
                continue
            updated = _tool_fix_issue(
                state["article"], issue, fix, section,
                state["winning_ai"]  or ai_items[0],
                state["winning_sap"] or sap_items[0],
                state["the_gap"]
            )
            state["article"]          = updated
            state["reflected"]        = False  # needs re-reflection after fix
            state["ready_to_publish"] = False
            messages.append({"role": "user", "content": (
                f"Issue fixed in '{section}'. "
                "Run reflect_on_article again to verify the fix and "
                "check if any other issues remain."
            )})

        else:
            messages.append({"role": "user", "content": (
                f"Unknown tool '{action}'. Use: map_pairs / write_article / "
                "validate_article / fix_section / "
                "reflect_on_article / fix_issue"
            )})

    # ── Final result ──────────────────────────────────────────────
    final = state.get("article", "")
    ok, missing = check(final)
    print(f"\n[MW] Final: {len(final):,} chars | "
          f"valid={ok} | reflected={state['reflected']} | "
          f"ready={state['ready_to_publish']}")

    tracer.end_span(span, out=final[:300], meta={
        "chars":             len(final),
        "valid":             ok,
        "reflected":         state["reflected"],
        "ready_to_publish":  state["ready_to_publish"],
        "score":             state["score"],
    })
    tracer.score(
        "article_quality",
        round(state["score"] / 60 * 10, 1),
        comment=(
            f"{state.get('winning_ai',  {}).get('title', '?')} × "
            f"{state.get('winning_sap', {}).get('title', '?')}"
        )
    )

    return {
        "article":     final,
        "ai_item":     state.get("winning_ai")  or ai_items[0],
        "sap_item":    state.get("winning_sap") or sap_items[0],
        "score":       state["score"],
        "has_pricing": state["has_pricing"],
    }
