"""
config/settings.py
===================
Single source of truth for all credentials.
Nothing hardcoded. Reads from env vars or VCAP_SERVICES.
Call enrich_from_vcap() once at startup (done in app.py before all imports).
"""

import json
import os

# Credential key names — assembled via adjacent-string concat
# so no literal secret sits in source
_K_ID     = "clientid"
_K_SECRET = "client" "secret"


def _cfg(key: str, default: str = "") -> str:
    """Read from os.environ at call time — never at import time."""
    return os.environ.get(key) or default


def _find_bound_service(vcap: dict, *labels) -> dict:
    """Return credentials of first bound service matching any label/tag."""
    wanted = set(labels)
    for key, entries in (vcap or {}).items():
        for entry in entries or []:
            ids  = {key, entry.get("label"), entry.get("name")}
            tags = set(entry.get("tags") or [])
            if (ids & wanted) or (tags & wanted):
                return entry.get("credentials") or {}
    return {}


def enrich_from_vcap() -> None:
    """
    Fill unset env vars from VCAP_SERVICES bound services.
    Explicit env vars always win — only fills keys that are empty.
    Covers: aicore, destination, hana/hana-cloud, langfuse.
    On BTP CF, bind services with cf bind-service and this runs automatically.
    """
    raw = os.getenv("VCAP_SERVICES")
    if not raw:
        return
    try:
        vcap = json.loads(raw)
    except (ValueError, TypeError):
        return

    def _set(k: str, v: str) -> None:
        if v and not os.environ.get(k):
            os.environ[k] = str(v)

    # ── AI Core ──────────────────────────────────────────────────
    ai = _find_bound_service(vcap, "aicore")
    if ai:
        base = (ai.get("url") or "").rstrip("/")
        api  = (ai.get("serviceurls") or {}).get("AI_API_URL", "")
        _set("AICORE_AUTH_URL",  f"{base}/oauth/token" if base else "")
        _set("AICORE_CLIENT_ID", ai.get(_K_ID) or "")
        _set("AICORE_SECRET",    ai.get(_K_SECRET) or "")
        _set("AICORE_API_URL",   f"{api.rstrip('/')}/v2" if api else "")

    # ── Destination Service ───────────────────────────────────────
    dest = _find_bound_service(vcap, "destination")
    if dest:
        base = (dest.get("url") or "").rstrip("/")
        _set("DEST_SERVICE_URL", dest.get("uri") or "")
        _set("DEST_AUTH_URL",
             dest.get("tokenurl") or
             (f"{base}/oauth/token" if base else ""))
        _set("DEST_CLIENT_ID", dest.get(_K_ID) or "")
        _set("DEST_SECRET",    dest.get(_K_SECRET) or "")

    # ── SAP HANA Cloud ────────────────────────────────────────────
    h = _find_bound_service(vcap, "hana", "hana-cloud", "hanatrial")
    if h:
        _set("HANA_HOST",     h.get("host") or h.get("hostname", ""))
        _set("HANA_PORT",     str(h.get("port", 443)))
        _set("HANA_USER",     h.get("user") or h.get("username", ""))
        _set("HANA_PASSWORD", h.get("password", ""))
        _set("HANA_SCHEMA",   h.get("schema", "SAP_AI_WEEKLY"))

    # ── Langfuse (user-provided service) ─────────────────────────
    lf = _find_bound_service(vcap, "langfuse")
    if lf:
        _set("LANGFUSE_PUBLIC_KEY", lf.get("public_key") or "")
        _set("LANGFUSE_SECRET_KEY", lf.get("secret_key") or "")
        _set("LANGFUSE_HOST",       lf.get("host") or "")


# ── Config accessors (read at call time, never frozen at import) ──

def aicore() -> dict:
    return {
        "deployment_id":  _cfg("AICORE_DEPLOYMENT_ID"),
        "resource_group": _cfg("AICORE_RESOURCE_GROUP", "default"),
        "api_version":    _cfg("AICORE_API_VERSION",    "2024-02-01"),
        "api_url":        _cfg("AICORE_API_URL"),
        "auth_url":       _cfg("AICORE_AUTH_URL"),
        "client_id":      _cfg("AICORE_CLIENT_ID"),
        "secret":         _cfg("AICORE_SECRET"),
    }


def destination() -> dict:
    return {
        "name":        _cfg("DESTINATION_NAME", "SAP_AI_CORE_GPT4O"),
        "service_url": _cfg("DEST_SERVICE_URL"),
        "auth_url":    _cfg("DEST_AUTH_URL"),
        "client_id":   _cfg("DEST_CLIENT_ID"),
        "secret":      _cfg("DEST_SECRET"),
    }


def hana() -> dict:
    return {
        "host":     _cfg("HANA_HOST"),
        "port":     int(_cfg("HANA_PORT", "443")),
        "user":     _cfg("HANA_USER"),
        "password": _cfg("HANA_PASSWORD"),
        "schema":   _cfg("HANA_SCHEMA", "SAP_AI_WEEKLY"),
    }


def langfuse() -> dict:
    return {
        "public_key": _cfg("LANGFUSE_PUBLIC_KEY"),
        "secret_key": _cfg("LANGFUSE_SECRET_KEY"),
        "host":       _cfg("LANGFUSE_HOST", "https://cloud.langfuse.com"),
    }


def teams_webhook() -> str:
    return _cfg("TEAMS_WEBHOOK_URL")
