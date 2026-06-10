"""
tools/teams.py
===============
Post article to Microsoft Teams as Adaptive Card.
Save local .txt backup.
Deterministic tools — no reasoning, always same action.
"""

import requests
from datetime import date
from pathlib import Path
from config.settings import teams_webhook


def post(article: str, title: str) -> str:
    """Post article to Teams channel. Returns status string."""
    url = teams_webhook()
    if not url:
        return "⚠️  TEAMS_WEBHOOK_URL not set — skipping post"

    body = (article if len(article) <= 24000
            else article[:24000] + "\n\n[Full article saved locally]")

    payload = {
        "type": "message",
        "attachments": [{
            "contentType": "application/vnd.microsoft.card.adaptive",
            "content": {
                "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
                "type": "AdaptiveCard",
                "version": "1.4",
                "body": [
                    {
                        "type": "TextBlock",
                        "text": "⚡ SAP × AI Weekly Brief",
                        "size": "Small", "color": "Accent",
                        "weight": "Bolder", "wrap": True,
                    },
                    {
                        "type": "TextBlock",
                        "text": title,
                        "size": "Large", "weight": "Bolder", "wrap": True,
                    },
                    {
                        "type": "TextBlock",
                        "text": (
                            "For: Architects · BTP Devs · HANA Engineers · "
                            "Integration · AI/ML · Automation · "
                            "Functional Consultants · Managers · Freshers"
                        ),
                        "isSubtle": True, "size": "Small", "wrap": True,
                    },
                    {
                        "type": "TextBlock",
                        "text": "─" * 38,
                        "isSubtle": True, "size": "Small",
                    },
                    {
                        "type": "TextBlock",
                        "text": body,
                        "wrap": True, "spacing": "Medium",
                    },
                    {
                        "type": "TextBlock",
                        "text": "─" * 38,
                        "isSubtle": True, "size": "Small",
                    },
                    {
                        "type": "TextBlock",
                        "text": "🤖 SAP AI Weekly Agent · SAP AI Core + GPT-4o",
                        "isSubtle": True, "size": "Small", "wrap": True,
                    },
                ],
                "actions": [
                    {
                        "type": "Action.OpenUrl",
                        "title": "SAP Discovery Center",
                        "url": "https://discovery-center.cloud.sap",
                    },
                    {
                        "type": "Action.OpenUrl",
                        "title": "SAP AI Core Docs",
                        "url": "https://help.sap.com/docs/sap-ai-core",
                    },
                    {
                        "type": "Action.OpenUrl",
                        "title": "SAP Community",
                        "url": "https://community.sap.com",
                    },
                ],
            },
        }],
    }

    try:
        r = requests.post(
            url, json=payload,
            headers={"Content-Type": "application/json"},
            timeout=15,
        )
        return ("✅ Posted to Teams"
                if r.status_code in (200, 202)
                else f"❌ Teams {r.status_code}: {r.text[:200]}")
    except Exception as e:
        return f"❌ Teams error: {e}"


def backup(article: str) -> str:
    """Save article as timestamped .txt. Returns file path."""
    week = date.today().strftime("%Y_W%W")
    path = Path(f"sap_ai_brief_{week}.txt")
    path.write_text(article, encoding="utf-8")
    return str(path.resolve())
