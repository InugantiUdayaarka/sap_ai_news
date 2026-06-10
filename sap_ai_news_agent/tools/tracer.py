"""
tools/tracer.py
================
Langfuse tracing. Gracefully no-ops if not configured.
Traces every agent step, tool call, token usage, and quality scores.
"""

from __future__ import annotations
from datetime import date
from typing import Any
from config.settings import langfuse as lf_cfg

_client = None


def _lf():
    global _client
    if _client is not None:
        return _client
    cfg = lf_cfg()
    if not (cfg["public_key"] and cfg["secret_key"]):
        return None
    try:
        from langfuse import Langfuse
        _client = Langfuse(
            public_key = cfg["public_key"],
            secret_key = cfg["secret_key"],
            host       = cfg["host"],
        )
        print("[Langfuse] ✅ connected")
        return _client
    except Exception as e:
        print(f"[Langfuse] disabled: {e}")
        return None


class RunTracer:
    """
    Wraps one weekly run.
    All methods are no-ops when Langfuse is not configured.
    """

    def __init__(self):
        name = f"sap_ai_weekly_{date.today().strftime('%Y_W%W')}"
        self._trace = None
        lf = _lf()
        if lf:
            try:
                self._trace = lf.trace(name=name)
                print(f"[Langfuse] trace: {name}")
            except Exception as e:
                print(f"[Langfuse] trace failed: {e}")

    def span(self, name: str, inp: Any = None):
        """Start a span for one agent step."""
        if self._trace:
            try:
                return self._trace.span(
                    name  = name,
                    input = str(inp)[:1000] if inp else None,
                )
            except Exception:
                pass
        return None

    def end_span(self, span, out: Any = None, meta: dict = None) -> None:
        if span:
            try:
                span.end(
                    output   = str(out)[:1000] if out else None,
                    metadata = meta or {},
                )
            except Exception:
                pass

    def score(self, name: str, value: float, comment: str = "") -> None:
        lf = _lf()
        if lf and self._trace:
            try:
                lf.score(
                    trace_id = self._trace.id,
                    name     = name,
                    value    = value,
                    comment  = comment,
                )
            except Exception:
                pass

    def flush(self) -> None:
        lf = _lf()
        if lf:
            try:
                lf.flush()
            except Exception:
                pass
