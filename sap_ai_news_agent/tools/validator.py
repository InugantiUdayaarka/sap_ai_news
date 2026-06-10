"""
tools/validator.py
===================
Structural section check. No LLM call — pure string matching.
Used inside the mapper+writer+reflector agent's ReAct loop.
"""

REQUIRED = [
    "THE INSIGHT",
    "THE BIG PICTURE",
    "HOW AI MEETS THE SAP GAP",
    "IMPLEMENTATION",
    "WHAT IT CHANGES",
    "WATCH OUT",
    "TRY IT NOW",
    "THE NON-OBVIOUS INSIGHT",
    "FOR TECHNICAL PEOPLE",
    "FOR FUNCTIONAL PEOPLE",
    "BUSINESS IMPACT",
    "GLOSSARY",
    "RESOURCES",
]

MIN_CHARS = 2500


def check(article: str) -> tuple[bool, list[str]]:
    """Returns (all_present, list_of_missing_sections)."""
    if not article or len(article) < MIN_CHARS:
        return False, [
            f"Article too short ({len(article or '')} chars, need {MIN_CHARS}+)"
        ]
    upper   = article.upper()
    missing = [s for s in REQUIRED if s not in upper]
    return not missing, missing
