"""
Keyword expander — when a keyword yields < 5 jobs, auto-expand to related terms.
"""
from datetime import datetime, timezone

from agent.profiles import active as _profile
from db.database import get_conn

# Expansion map: primary term → list of related alternatives
_EXPANSIONS: dict[str, list[str]] = _profile.EXPANSIONS


def expand(keyword: str) -> list[str]:
    """Return list of related search terms for a keyword (including the original)."""
    key = keyword.lower().strip()
    extras = _EXPANSIONS.get(key, [])
    return [keyword] + extras


def log_expansion(original: str, expanded: str, jobs_found: int) -> None:
    """Record that an expansion was triggered and how many jobs it returned."""
    with get_conn() as conn:
        conn.execute(
            """INSERT INTO keyword_expansions (original, expanded, triggered_at, jobs_found)
               VALUES (?, ?, ?, ?)""",
            (original, expanded, datetime.now(timezone.utc).isoformat(), jobs_found),
        )


def get_expansions_for(keyword: str, min_yield: int = 5) -> list[str]:
    """
    Return additional keywords to try if base keyword is historically low-yield.
    Checks DB for past expansions; returns expanded list if base avg < min_yield.
    """
    expansions = expand(keyword)
    with get_conn() as conn:
        # Check recent yield for this keyword
        row = conn.execute(
            """SELECT AVG(jobs_found) as avg_yield
               FROM keyword_expansions
               WHERE original = ? AND triggered_at > datetime('now', '-7 days')""",
            (keyword,),
        ).fetchone()
    # If we've seen low yield historically, return expansions; else just base
    avg = row["avg_yield"] if row and row["avg_yield"] is not None else min_yield
    if avg < min_yield:
        return expansions
    return [keyword]
