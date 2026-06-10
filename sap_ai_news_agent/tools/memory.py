"""
tools/memory.py
================
Topic history using SAP HANA Cloud (primary) or local SQLite (fallback).

Why HANA over Object Store:
  - Queryable: "what topics last 8 weeks?"
  - Analytics-ready: connect to SAC for run history dashboard
  - Concurrent-safe: proper transactions
  - Enterprise-native: already in BTP subaccount

Table: SAP_AI_WEEKLY.SAP_AI_WEEKLY_MEMORY
  ID              BIGINT IDENTITY PK
  WEEK_ID         NVARCHAR(20)        e.g. "2025_W24"
  AI_TOPIC        NVARCHAR(500)
  SAP_TOPIC       NVARCHAR(500)
  HAS_PRICING     BOOLEAN
  SCORE           DECIMAL(5,2)
  RUN_DATE        DATE
  ARTICLE_PREVIEW NVARCHAR(2000)      first 2000 chars of article

VCAP enrichment: bind hana-cloud service on BTP CF and
HANA_* vars are filled automatically.
"""

import json
import os
import sqlite3
from datetime import date
from pathlib import Path

from config.settings import hana as hana_cfg

_TABLE    = "SAP_AI_WEEKLY_MEMORY"
_LOCAL_DB = Path(__file__).resolve().parent.parent / "memory.db"


# ── HANA connection ───────────────────────────────────────────────

def _hana_conn():
    """Return hdbcli connection or None if HANA not configured."""
    cfg = hana_cfg()
    if not (cfg["host"] and cfg["user"] and cfg["password"]):
        return None
    try:
        from hdbcli import dbapi
        conn = dbapi.connect(
            address  = cfg["host"],
            port     = cfg["port"],
            user     = cfg["user"],
            password = cfg["password"],
        )
        return conn
    except ImportError:
        print("[Memory] hdbcli not installed — using SQLite")
        return None
    except Exception as e:
        print(f"[Memory] HANA connect failed: {e} — using SQLite")
        return None


def _ensure_hana_table(conn) -> None:
    """Create HANA table if it doesn't exist."""
    cfg = hana_cfg()
    ddl = (
        f'CREATE TABLE IF NOT EXISTS "{cfg["schema"]}"."{_TABLE}" ('
        f'"ID" BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,'
        f'"WEEK_ID" NVARCHAR(20),'
        f'"AI_TOPIC" NVARCHAR(500),'
        f'"SAP_TOPIC" NVARCHAR(500),'
        f'"HAS_PRICING" BOOLEAN,'
        f'"SCORE" DECIMAL(5,2),'
        f'"RUN_DATE" DATE,'
        f'"ARTICLE_PREVIEW" NVARCHAR(2000)'
        f')'
    )
    try:
        cur = conn.cursor()
        cur.execute(ddl)
        conn.commit()
    except Exception as e:
        if "already exists" not in str(e).lower():
            print(f"[Memory] HANA table note: {e}")


# ── SQLite fallback ───────────────────────────────────────────────

def _sqlite_conn():
    conn = sqlite3.connect(str(_LOCAL_DB))
    conn.execute(
        f"CREATE TABLE IF NOT EXISTS {_TABLE} ("
        f"id INTEGER PRIMARY KEY AUTOINCREMENT,"
        f"week_id TEXT, ai_topic TEXT, sap_topic TEXT,"
        f"has_pricing INTEGER, score REAL,"
        f"run_date TEXT, article_preview TEXT)"
    )
    conn.commit()
    return conn


# ── Public API ────────────────────────────────────────────────────

def recent_topics(weeks: int = 8) -> list[str]:
    """
    Return 'ai_topic × sap_topic' strings from the last N weeks.
    Passed to the mapper agent so it avoids repeating recent topics.
    """
    conn    = _hana_conn()
    is_hana = conn is not None
    if not is_hana:
        conn = _sqlite_conn()

    try:
        cfg = hana_cfg()
        cur = conn.cursor()
        if is_hana:
            cur.execute(
                f'SELECT "AI_TOPIC","SAP_TOPIC" '
                f'FROM "{cfg["schema"]}"."{_TABLE}" '
                f'ORDER BY "RUN_DATE" DESC '
                f'FETCH FIRST {weeks} ROWS ONLY'
            )
        else:
            cur.execute(
                f"SELECT ai_topic, sap_topic FROM {_TABLE} "
                f"ORDER BY run_date DESC LIMIT {weeks}"
            )
        return [f"{r[0]} × {r[1]}" for r in cur.fetchall()]
    except Exception as e:
        print(f"[Memory] recent_topics error: {e}")
        return []
    finally:
        conn.close()


def append(
    ai_topic:        str,
    sap_topic:       str,
    has_pricing:     bool,
    score:           float,
    article_preview: str = "",
) -> None:
    """Save this week's run to HANA or SQLite."""
    conn    = _hana_conn()
    is_hana = conn is not None
    if not is_hana:
        conn = _sqlite_conn()

    week_id = date.today().strftime("%Y_W%W")
    preview = (article_preview or "")[:2000]

    try:
        if is_hana:
            _ensure_hana_table(conn)
            cfg = hana_cfg()
            conn.cursor().execute(
                f'INSERT INTO "{cfg["schema"]}"."{_TABLE}" '
                f'("WEEK_ID","AI_TOPIC","SAP_TOPIC","HAS_PRICING",'
                f'"SCORE","RUN_DATE","ARTICLE_PREVIEW") '
                f'VALUES (?,?,?,?,?,CURRENT_DATE,?)',
                (week_id, ai_topic[:500], sap_topic[:500],
                 has_pricing, round(score, 2), preview)
            )
        else:
            conn.execute(
                f"INSERT INTO {_TABLE} "
                f"(week_id,ai_topic,sap_topic,has_pricing,"
                f"score,run_date,article_preview) VALUES (?,?,?,?,?,?,?)",
                (week_id, ai_topic[:500], sap_topic[:500],
                 int(has_pricing), round(score, 2),
                 str(date.today()), preview)
            )
        conn.commit()
        store = "HANA Cloud" if is_hana else "SQLite"
        print(f"[Memory] ✅ Saved to {store}: "
              f"{week_id} | {ai_topic[:40]} × {sap_topic[:40]}")
    except Exception as e:
        print(f"[Memory] append error: {e}")
    finally:
        conn.close()


def get_history(weeks: int = 12) -> list[dict]:
    """Return full history for analytics or Langfuse context."""
    conn    = _hana_conn()
    is_hana = conn is not None
    if not is_hana:
        conn = _sqlite_conn()

    try:
        cfg = hana_cfg()
        cur = conn.cursor()
        if is_hana:
            cur.execute(
                f'SELECT "WEEK_ID","AI_TOPIC","SAP_TOPIC",'
                f'"HAS_PRICING","SCORE","RUN_DATE" '
                f'FROM "{cfg["schema"]}"."{_TABLE}" '
                f'ORDER BY "RUN_DATE" DESC '
                f'FETCH FIRST {weeks} ROWS ONLY'
            )
        else:
            cur.execute(
                f"SELECT week_id,ai_topic,sap_topic,"
                f"has_pricing,score,run_date "
                f"FROM {_TABLE} ORDER BY run_date DESC LIMIT {weeks}"
            )
        cols = ["week_id","ai_topic","sap_topic",
                "has_pricing","score","run_date"]
        return [dict(zip(cols, row)) for row in cur.fetchall()]
    except Exception as e:
        print(f"[Memory] get_history error: {e}")
        return []
    finally:
        conn.close()
