"""
Job Discovery Agent — standalone process.
Scrapes all 13 keywords across all sources every 15 minutes.

Performance notes:
  • httpx scrapers run first (no Playwright overhead), all keywords concurrently.
  • Playwright scrapers run concurrently, semaphore-limited to 4 pages.
  • Smart retry: httpx errors retried once after 5s.
  • Keyword expansion: if a keyword yields < 5 jobs, expansions are tried.
  • Description fetching: top 20 jobs by score get full description + rate.
  • Source health: per-source stats recorded; auto-disable after 5 consecutive errors.
"""
import asyncio
import os
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import httpx
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent.parent / ".env")

from db.database import (
    init_db, insert_jobs, save_run,
    get_new_jobs_since_run, purge_old_jobs, update_age_tiers,
)
from agent.classifier import classify, score, should_reject
from agent.description_fetcher import fetch_descriptions
from agent.keyword_expander import expand, log_expansion
from agent.health_monitor import (
    record_source_stats, disable_failing_sources, get_enabled_sources,
)
from agent.scrapers.base import browser_manager
from agent.scrapers.dice     import DiceScraper
from agent.scrapers.linkedin import LinkedInScraper
from agent.scrapers.judge    import JudgeScraper
from agent.scrapers.kforce   import KforceScraper
from agent.scrapers.insight  import InsightScraper
from agent.scrapers.tek      import TekScraper
from agent.scrapers.apex     import ApexScraper

# All keywords — every run scrapes all 13
ALL_KEYWORDS: list[str] = [
    # Track A
    "Full Stack Engineer",
    "Full Stack Java Developer",
    "Node.js Developer",
    "Backend Developer",
    "Java Developer",
    "AWS Engineer",
    "React Developer",
    "Angular Developer",
    "Software Engineer",
    # Track B
    "Full Stack AI Engineer",
    "GenAI Engineer",
    "LLM Engineer",
    "RAG Engineer",
    "Applied AI Engineer",
]

API_URL         = os.getenv("API_URL", "http://localhost:8000")
INTERNAL_SECRET = os.getenv("INTERNAL_SECRET", "job-discovery-internal-2024")

FAST_SCRAPERS = [LinkedInScraper(), KforceScraper(), InsightScraper(),
                 TekScraper(), ApexScraper()]
SLOW_SCRAPERS = [DiceScraper(), JudgeScraper()]

_RETRY_DELAY = 5  # seconds before retry on error


async def _run_scraper_with_retry(scraper, keyword: str) -> tuple[list, str | None]:
    """Run scraper; retry once after _RETRY_DELAY seconds on failure."""
    for attempt in range(2):
        try:
            jobs = await scraper.scrape(keyword)
            return jobs, None
        except Exception as exc:
            if attempt == 0:
                await asyncio.sleep(_RETRY_DELAY)
            else:
                return [], f"{scraper.source}:{keyword}: {exc}"
    return [], None


async def _scrape_keyword_with_expansion(
    scrapers: list,
    keyword: str,
    source_jobs: dict[str, list],
    source_errors: dict[str, str | None],
) -> list[dict]:
    """
    Scrape a keyword across all scrapers. If total yield < 5, try expansions.
    Accumulates results into source_jobs/source_errors dicts.
    """
    tasks = [_run_scraper_with_retry(s, keyword) for s in scrapers]
    results = await asyncio.gather(*tasks)

    keyword_jobs: list[dict] = []
    for scraper, (jobs, err) in zip(scrapers, results):
        name = scraper.source
        if err:
            source_errors[name] = source_errors.get(name) or err
        else:
            existing = source_jobs.get(name, [])
            existing.extend(jobs)
            source_jobs[name] = existing
        keyword_jobs.extend(jobs)

    # Keyword expansion if low yield
    if len(keyword_jobs) < 5:
        for alt_kw in expand(keyword)[1:]:  # skip original (index 0)
            alt_tasks = [_run_scraper_with_retry(s, alt_kw) for s in scrapers]
            alt_results = await asyncio.gather(*alt_tasks)
            alt_jobs: list[dict] = []
            for scraper, (jobs, err) in zip(scrapers, alt_results):
                name = scraper.source
                if err:
                    source_errors[name] = source_errors.get(name) or err
                else:
                    existing = source_jobs.get(name, [])
                    existing.extend(jobs)
                    source_jobs[name] = existing
                alt_jobs.extend(jobs)
            log_expansion(keyword, alt_kw, len(alt_jobs))
            keyword_jobs.extend(alt_jobs)
            if len(keyword_jobs) >= 5:
                break

    return keyword_jobs


async def run_discovery() -> None:
    run_id     = str(uuid.uuid4())
    started_at = datetime.now(timezone.utc).isoformat()
    t0         = time.monotonic()
    all_raw: list[dict] = []

    # 0. Housekeeping
    purged = purge_old_jobs(hours=24)
    if purged:
        print(f"[purge] Removed {purged} jobs older than 24h")
    update_age_tiers()

    print(f"\n{'='*60}")
    print(f"[{run_id[:8]}] Starting run — {len(ALL_KEYWORDS)} keywords × {len(FAST_SCRAPERS)+len(SLOW_SCRAPERS)} sources")

    # Check which sources are enabled
    enabled = get_enabled_sources()
    fast_scrapers = [s for s in FAST_SCRAPERS if s.source in enabled]
    slow_scrapers = [s for s in SLOW_SCRAPERS if s.source in enabled]

    # Per-source tracking
    source_jobs:   dict[str, list] = {s.source: [] for s in (fast_scrapers + slow_scrapers)}
    source_errors: dict[str, str | None] = {}
    source_timing: dict[str, float] = {}

    # 1. Fast scrapers — all 13 keywords, fully concurrent
    t_fast = time.monotonic()
    fast_tasks = [
        _scrape_keyword_with_expansion(fast_scrapers, kw, source_jobs, source_errors)
        for kw in ALL_KEYWORDS
    ]
    fast_keyword_results = await asyncio.gather(*fast_tasks)
    for jobs in fast_keyword_results:
        all_raw.extend(jobs)
    print(f"[{run_id[:8]}] Fast scrapers done: {len(all_raw)} raw  ({time.monotonic()-t_fast:.1f}s)")

    # 2. Playwright scrapers — all 13 keywords, semaphore in base
    t_slow = time.monotonic()
    slow_tasks = [
        _scrape_keyword_with_expansion(slow_scrapers, kw, source_jobs, source_errors)
        for kw in ALL_KEYWORDS
    ]
    slow_keyword_results = await asyncio.gather(*slow_tasks)
    for jobs in slow_keyword_results:
        all_raw.extend(jobs)
    print(f"[{run_id[:8]}] All scrapers done: {len(all_raw)} raw  ({time.monotonic()-t_slow:.1f}s)")

    # 3. Filter → classify → score
    processed: list[dict] = []
    for job in all_raw:
        if not job.get("job_url") or not job.get("job_title"):
            continue
        if should_reject(job):
            continue
        cls = classify(job)
        job["track"]           = cls["track"]
        job["relevance_score"] = score(job, cls["track"])
        processed.append(job)
    print(f"[{run_id[:8]}] After filter/classify: {len(processed)}")

    # 4. Fetch full descriptions for top 20 by score
    if processed:
        t_desc = time.monotonic()
        processed = await fetch_descriptions(processed)
        # Re-score with description data (rate_min may now be set)
        for job in processed:
            job["relevance_score"] = score(job, job.get("track", "A"))
        print(f"[{run_id[:8]}] Descriptions fetched  ({time.monotonic()-t_desc:.1f}s)")

    # 5. Insert — cap 100 per run
    jobs_new = insert_jobs(processed, run_id, cap=100)
    print(f"[{run_id[:8]}] New jobs inserted: {jobs_new}")

    # 6. Build source stats and record health
    stats: dict[str, dict] = {}
    all_scrapers = fast_scrapers + slow_scrapers
    for scraper in all_scrapers:
        name = scraper.source
        jobs_list = source_jobs.get(name, [])
        err = source_errors.get(name)
        stats[name] = {
            "jobs_found": len(jobs_list),
            "error": err,
            "duration_ms": 0,
        }
    record_source_stats(run_id, stats)
    newly_disabled = disable_failing_sources()
    if newly_disabled:
        print(f"[health] Auto-disabled: {newly_disabled}")

    # 7. Save run record
    finished_at = datetime.now(timezone.utc).isoformat()
    all_errors = [v for v in source_errors.values() if v]
    save_run({
        "id":           run_id,
        "started_at":   started_at,
        "finished_at":  finished_at,
        "jobs_found":   len(processed),
        "jobs_new":     jobs_new,
        "keyword_a":    ALL_KEYWORDS[0],
        "keyword_b":    ALL_KEYWORDS[8],
        "errors":       "; ".join(all_errors[:10]) if all_errors else "",
        "source_stats": stats,
        "source_yields": {k: v["jobs_found"] for k, v in stats.items()},
    })

    # 8. Notify API → WebSocket broadcast
    if jobs_new > 0:
        new_jobs = get_new_jobs_since_run(run_id, limit=jobs_new)
        await _notify_api(run_id, jobs_new, new_jobs)

    # 9. Close Playwright browser to free RAM
    await browser_manager.close()

    elapsed = time.monotonic() - t0
    print(f"[{run_id[:8]}] Run complete in {elapsed:.1f}s  new={jobs_new}  errors={len(all_errors)}")
    if all_errors:
        print(f"  Errors: {all_errors[:5]}")


async def _notify_api(run_id: str, jobs_new: int, jobs: list) -> None:
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            await client.post(
                f"{API_URL}/internal/notify",
                json={"run_id": run_id, "jobs_new": jobs_new, "jobs": jobs},
                headers={"X-Internal-Secret": INTERNAL_SECRET},
            )
    except Exception as exc:
        print(f"[notify] {exc}")


async def daily_purge() -> None:
    """Wipe all jobs older than 24 hours. Runs every day at midnight."""
    removed = purge_old_jobs(hours=24)
    print(f"[daily-purge] Removed {removed} jobs older than 24h")
    update_age_tiers()


async def main() -> None:
    init_db()
    print("SQLite DB initialised.")

    # Purge stale jobs from previous sessions on startup
    removed = purge_old_jobs(hours=24)
    if removed:
        print(f"[startup-purge] Removed {removed} stale jobs")

    await run_discovery()

    scheduler = AsyncIOScheduler()
    scheduler.add_job(run_discovery, "interval", minutes=15, id="discovery")
    # Hard purge every day at midnight (local time)
    scheduler.add_job(daily_purge, "cron", hour=0, minute=0, id="daily_purge")
    scheduler.start()
    print("Scheduler running — scrape every 15 min, purge daily at midnight.")

    try:
        while True:
            await asyncio.sleep(60)
    except (KeyboardInterrupt, SystemExit):
        scheduler.shutdown()
        await browser_manager.close()
        print("Agent stopped.")


if __name__ == "__main__":
    asyncio.run(main())
