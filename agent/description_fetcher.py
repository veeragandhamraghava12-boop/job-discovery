"""
Description fetcher — pulls full job descriptions from detail pages.
Also extracts salary/rate information from description text.
"""
import asyncio
import re
from typing import Optional

import httpx
from bs4 import BeautifulSoup

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/122.0.0.0 Safari/537.36"
    ),
}

# Rate/salary regex patterns — (pattern, is_annual) tuples, ordered most-specific first
_RATE_PATTERNS: list[tuple[re.Pattern, bool]] = [
    # $85-95/hr  or  $85-$95/hr
    (re.compile(r'\$(\d+)\s*[-–]\s*\$?(\d+)\s*/\s*h(?:ou)?r', re.I),        False),
    # $85/hr  or  $85/hour
    (re.compile(r'\$(\d+(?:\.\d+)?)\s*/\s*h(?:ou)?r', re.I),                 False),
    # 85-95/hr  or  85 - 95 per hour
    (re.compile(r'\b(\d+)\s*[-–]\s*(\d+)\s*/\s*h(?:ou)?r', re.I),            False),
    (re.compile(r'\b(\d+)\s*[-–]\s*(\d+)\s+per\s+hour', re.I),               False),
    # $120/hour  or  120 per hour
    (re.compile(r'\b(\d+)\s+per\s+hour', re.I),                               False),
    # $120k  (annual — convert to hourly ÷ 2000)
    (re.compile(r'\$(\d+)\s*k\b', re.I),                                      True),
    # salary range: $100,000 - $130,000
    (re.compile(r'\$(\d{2,3}),\d{3}\s*[-–]\s*\$(\d{2,3}),\d{3}', re.I),     True),
]


def extract_rate(text: str) -> tuple[Optional[int], Optional[int]]:
    """
    Parse hourly rate from a description string.
    Returns (rate_min, rate_max) in $/hr integers, or (None, None).
    """
    if not text:
        return None, None

    for pat, is_annual in _RATE_PATTERNS:
        m = pat.search(text)
        if not m:
            continue
        groups = m.groups()
        try:
            if len(groups) == 2 and groups[1]:
                lo, hi = int(float(groups[0])), int(float(groups[1]))
                if is_annual:
                    lo, hi = lo * 1000 // 2000, hi * 1000 // 2000
                elif lo > 500:
                    lo, hi = lo // 2000, hi // 2000
                elif hi > 500:
                    lo, hi = lo // 2000, hi // 2000
                if 15 <= lo <= 350 and 15 <= hi <= 350:
                    return min(lo, hi), max(lo, hi)
            else:
                val = int(float(groups[0]))
                if is_annual:
                    val = val * 1000 // 2000
                elif val > 500:
                    val = val // 2000
                if 15 <= val <= 350:
                    return val, val
        except (ValueError, TypeError):
            continue

    return None, None


def _extract_text(html: str, url: str) -> str:
    """Extract readable description text from a job detail page."""
    soup = BeautifulSoup(html, "lxml")
    # Remove boilerplate
    for tag in soup.find_all(["script", "style", "nav", "header", "footer"]):
        tag.decompose()

    # Common job description container selectors
    for sel in [
        "[class*='description']", "[class*='job-detail']",
        "[class*='JobDetail']", "[id*='description']",
        "article", "main",
    ]:
        el = soup.select_one(sel)
        if el and len(el.get_text(strip=True)) > 100:
            return el.get_text(separator=" ", strip=True)[:3000]

    return soup.get_text(separator=" ", strip=True)[:3000]


def prioritize_jobs(jobs: list[dict]) -> list[dict]:
    """Return top 20 jobs by relevance_score to fetch descriptions for."""
    scored = sorted(jobs, key=lambda j: j.get("relevance_score", 0), reverse=True)
    return scored[:20]


async def fetch_descriptions(jobs: list[dict]) -> list[dict]:
    """
    Fetch full descriptions for up to 20 highest-scored jobs.
    Updates each job dict in-place with 'description', 'rate_min', 'rate_max', 'rate_raw'.
    Returns the modified list.
    """
    targets = prioritize_jobs([j for j in jobs if not j.get("description")])
    if not targets:
        return jobs

    async with httpx.AsyncClient(
        headers=_HEADERS,
        timeout=10,
        follow_redirects=True,
    ) as client:
        responses = await asyncio.gather(
            *[client.get(j["job_url"]) for j in targets],
            return_exceptions=True,
        )

    for job, resp in zip(targets, responses):
        if isinstance(resp, Exception) or resp.status_code != 200:
            continue
        try:
            desc = _extract_text(resp.text, job["job_url"])
            job["description"] = desc
            r_min, r_max = extract_rate(desc)
            if r_min:
                job["rate_min"] = r_min
                job["rate_max"] = r_max
                job["rate_raw"] = f"${r_min}–${r_max}/hr" if r_min != r_max else f"${r_min}/hr"
        except Exception:
            pass

    return jobs
