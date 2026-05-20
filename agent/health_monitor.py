"""
Source health monitor — tracks per-source yield, detects failures,
auto-disables sources that error 5 consecutive runs.
"""
import json
import logging
from datetime import datetime, timezone

from db.database import get_conn

logger = logging.getLogger(__name__)

CONSECUTIVE_ERROR_LIMIT = 5


def record_source_stats(run_id: str, stats: dict[str, dict]) -> None:
    """
    Persist per-source stats into runs.source_stats column.
    stats = { "Dice": {"jobs_found": 12, "error": None, "duration_ms": 340}, ... }
    """
    with get_conn() as conn:
        conn.execute(
            "UPDATE runs SET source_stats = ? WHERE id = ?",
            (json.dumps(stats), run_id),
        )

        # Update sources table
        for source_name, s in stats.items():
            err = s.get("error")
            jobs = s.get("jobs_found", 0)
            now = datetime.now(timezone.utc).isoformat()

            if err:
                # Increment consecutive_errors
                conn.execute(
                    """INSERT INTO sources (name, consecutive_errors, enabled)
                       VALUES (?, 1, 1)
                       ON CONFLICT(name) DO UPDATE SET
                         consecutive_errors = consecutive_errors + 1
                    """,
                    (source_name,),
                )
            else:
                # Reset on success
                conn.execute(
                    """INSERT INTO sources (name, enabled, consecutive_errors, last_success, total_jobs)
                       VALUES (?, 1, 0, ?, ?)
                       ON CONFLICT(name) DO UPDATE SET
                         consecutive_errors = 0,
                         last_success = excluded.last_success,
                         total_jobs = total_jobs + excluded.total_jobs
                    """,
                    (source_name, now, jobs),
                )


def disable_failing_sources() -> list[str]:
    """
    Auto-disable any source that has >= CONSECUTIVE_ERROR_LIMIT consecutive errors.
    Returns list of newly disabled source names.
    """
    disabled = []
    with get_conn() as conn:
        rows = conn.execute(
            """SELECT name FROM sources
               WHERE consecutive_errors >= ? AND enabled = 1""",
            (CONSECUTIVE_ERROR_LIMIT,),
        ).fetchall()
        for row in rows:
            name = row["name"]
            conn.execute(
                "UPDATE sources SET enabled = 0 WHERE name = ?", (name,)
            )
            disabled.append(name)
            logger.warning(
                "Source %s AUTO-DISABLED after %d consecutive errors",
                name, CONSECUTIVE_ERROR_LIMIT,
            )
    return disabled


def get_enabled_sources() -> set[str]:
    """Return names of currently enabled sources."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT name FROM sources WHERE enabled = 1"
        ).fetchall()
    return {r["name"] for r in rows}


def get_source_health() -> list[dict]:
    """Return health status for all sources."""
    with get_conn() as conn:
        rows = conn.execute(
            """SELECT name, enabled, consecutive_errors, last_success, total_jobs
               FROM sources ORDER BY name"""
        ).fetchall()

    result = []
    for r in rows:
        errs = r["consecutive_errors"] or 0
        if not r["enabled"]:
            status = "disabled"
        elif errs >= CONSECUTIVE_ERROR_LIMIT:
            status = "error"
        elif errs > 0:
            status = "degraded"
        else:
            status = "healthy"
        result.append({
            "source":             r["name"],
            "status":             status,
            "enabled":            bool(r["enabled"]),
            "consecutive_errors": errs,
            "last_success":       r["last_success"],
            "total_jobs":         r["total_jobs"] or 0,
        })
    return result


def check_low_yield_sources(stats: dict[str, dict]) -> None:
    """Log a warning if a source returned 0 jobs."""
    for source, s in stats.items():
        if s.get("jobs_found", 0) == 0 and not s.get("error"):
            logger.warning("Source %s returned 0 jobs this run", source)
