"""
tools/llm.py
=============
SAP AI Core GPT-4o wrapper.

Two call modes:
  call_llm()             — standard completion (no web search)
  call_llm_with_search() — with GPT-4o web_search_preview tool enabled

Both modes:
  - DIRECT if all AICORE_* vars present
  - DESTINATION otherwise via BTP Destination Service
  - Token cached, auto-refreshed 5min before expiry
  - No secrets hardcoded — all read via config at call time
"""

import time
from datetime import datetime, timedelta
import requests
from config.settings import aicore, destination

HTTP_TIMEOUT  = 180
_token_cache: dict = {}


# ── Token management ──────────────────────────────────────────────

def _fetch_token(url: str, client_id: str, secret: str) -> str:
    """Fetch OAuth2 client_credentials token with caching."""
    key = f"{url}::{client_id}"
    c   = _token_cache.get(key)
    if c and datetime.now() < c["exp"]:
        return c["tok"]
    r = requests.post(
        url,
        data={"grant_type": "client_credentials"},
        auth=(client_id, secret),
        timeout=30,
    )
    r.raise_for_status()
    d = r.json()
    _token_cache[key] = {
        "tok": d["access_token"],
        "exp": datetime.now() + timedelta(
            seconds=int(d.get("expires_in", 3600)) - 300),
    }
    return d["access_token"]


# ── Resolve endpoint + token ──────────────────────────────────────

def _resolve() -> tuple[str, str]:
    """
    Returns (api_base_url, bearer_token).
    DIRECT mode if all AICORE_* vars present, else DESTINATION mode.
    """
    ai  = aicore()
    dst = destination()

    if ai["auth_url"] and ai["client_id"] and ai["secret"] and ai["api_url"]:
        print("[LLM] DIRECT mode")
        return (
            ai["api_url"].rstrip("/"),
            _fetch_token(ai["auth_url"], ai["client_id"], ai["secret"]),
        )

    if (dst["service_url"] and dst["auth_url"]
            and dst["client_id"] and dst["secret"]):
        print("[LLM] DESTINATION mode")
        dt  = _fetch_token(dst["auth_url"], dst["client_id"], dst["secret"])
        r   = requests.get(
            f"{dst['service_url'].rstrip('/')}/destination-configuration"
            f"/v1/destinations/{dst['name']}",
            headers={"Authorization": f"Bearer {dt}"},
            timeout=30,
        )
        r.raise_for_status()
        d   = r.json()
        url = d.get("destinationConfiguration", {}).get("URL", "")
        tok = (d.get("authTokens") or [{}])[0].get("value", "")
        if not (url and tok):
            raise RuntimeError(
                f"Destination '{dst['name']}' missing URL or authToken. "
                "Set authentication type to OAuth2ClientCredentials."
            )
        return url.rstrip("/"), tok

    raise RuntimeError(
        "AI Core not configured. Set ALL 4 of one mode:\n"
        "  DIRECT      : AICORE_API_URL / AICORE_AUTH_URL / "
        "AICORE_CLIENT_ID / AICORE_SECRET\n"
        "  DESTINATION : DEST_SERVICE_URL / DEST_AUTH_URL / "
        "DEST_CLIENT_ID / DEST_SECRET\n"
        "Or bind services on BTP CF (VCAP_SERVICES)."
    )


# ── Core LLM call ─────────────────────────────────────────────────

def _call(
    messages:    list[dict],
    max_tokens:  int,
    temperature: float,
    label:       str,
    tools:       list[dict] | None = None,
) -> str:
    """Internal: make the API call with optional tools."""
    ai = aicore()
    if not ai["deployment_id"]:
        raise RuntimeError(
            "AICORE_DEPLOYMENT_ID not set. Check .env or VCAP_SERVICES."
        )
    base, token = _resolve()
    url = (
        f"{base}/inference/deployments/{ai['deployment_id']}"
        f"/chat/completions?api-version={ai['api_version']}"
    )
    headers = {
        "Authorization":     f"Bearer {token}",
        "Content-Type":      "application/json",
        "AI-Resource-Group": ai["resource_group"],
    }
    body: dict = {
        "messages":    messages,
        "max_tokens":  max_tokens,
        "temperature": temperature,
    }
    if tools:
        body["tools"]       = tools
        body["tool_choice"] = "auto"

    t0 = time.time()
    r  = requests.post(url, headers=headers, json=body, timeout=HTTP_TIMEOUT)

    if r.status_code >= 400:
        raise RuntimeError(f"AI Core {r.status_code}: {r.text[:400]}")

    d = r.json()
    u = d.get("usage", {})
    print(
        f"[LLM] {label or 'call'} ✅ {time.time()-t0:.1f}s "
        f"| in={u.get('prompt_tokens','?')} "
        f"out={u.get('completion_tokens','?')}"
    )
    return d["choices"][0]["message"].get("content") or ""


# ── Public API ────────────────────────────────────────────────────

def call_llm(
    messages:    list[dict],
    max_tokens:  int   = 7000,
    temperature: float = 0.7,
    label:       str   = "",
) -> str:
    """Standard GPT-4o call. No web search."""
    return _call(messages, max_tokens, temperature, label, tools=None)


def call_llm_with_search(
    messages:    list[dict],
    max_tokens:  int   = 1000,
    temperature: float = 0.7,
    label:       str   = "",
) -> str:
    """
    GPT-4o call with web_search_preview tool enabled.
    Model autonomously decides when to search the web.
    Falls back to standard call if web_search_preview not supported.
    """
    try:
        return _call(
            messages, max_tokens, temperature, label,
            tools=[{"type": "web_search_preview"}],
        )
    except RuntimeError as e:
        if "web_search" in str(e).lower() or "400" in str(e):
            print(f"[LLM] web_search_preview unsupported — "
                  f"falling back to standard call")
            return _call(messages, max_tokens, temperature,
                         label + "_fallback", tools=None)
        raise
