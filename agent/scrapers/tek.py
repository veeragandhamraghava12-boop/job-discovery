"""
TEKsystems scraper — sitemap + JSON-LD (no Playwright needed).
Searches all sitemap pages for keyword-matching tech roles,
then extracts structured data from each matching job page.
"""
import asyncio
import json
import re

from .base import BaseScraper, make_client

_BASE      = "https://careers.teksystems.com"
_SITEMAPS  = [f"{_BASE}/us/en/sitemap{i}.xml" for i in range(1, 5)]
_HEADERS   = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/122.0.0.0 Safari/537.36"
    ),
}

# Broader tech synonyms: if ANY of these appear in the URL slug
# alongside the search keyword words, we fetch the page.
_FALLBACK_TECH = frozenset([
    "software", "developer", "devops", "fullstack", "full-stack",
    "java", "python", "react", "angular", "node", "aws", "cloud",
    "typescript", "javascript", "kubernetes", "docker", "microservice",
    "backend", "frontend", "api", "platform", "llm", "genai",
    "machine-learning", "data-engineer", "mlops", "ai-engineer",
])


def _slug_matches(url: str, kw_words: list[str]) -> bool:
    slug = url.rsplit("/", 1)[-1].lower()
    # Primary: at least one keyword word in slug
    if any(w in slug for w in kw_words):
        return True
    # Fallback: combined tech signal check — at least 2 tech tokens present
    hits = sum(1 for t in _FALLBACK_TECH if t in slug)
    return hits >= 2


def _extract_job(url: str, html: str) -> dict | None:
    """Pull contract job data from JSON-LD on a TEKsystems job page."""
    m = re.search(
        r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>',
        html, re.S
    )
    if not m:
        return None
    try:
        data = json.loads(m.group(1))
    except Exception:
        return None

    emp_types = data.get("employmentType", [])
    if isinstance(emp_types, str):
        emp_types = [emp_types]
    if not any("contract" in e.lower() for e in emp_types):
        return None

    title = data.get("title", "")
    if not title:
        return None

    addr  = data.get("jobLocation", {}).get("address", {})
    city  = addr.get("addressLocality", "")
    state = addr.get("addressRegion", "")
    loc   = f"{city}, {state}".strip(", ") or "United States"

    desc = data.get("description", "")
    if "remote" in desc.lower()[:500]:
        loc = f"Remote — {loc}" if loc else "Remote"

    return {
        "job_title":       title,
        "company":         "TEKsystems",
        "location":        loc,
        "job_url":         url,
        "employment_type": "Contract",
        "date_posted":     data.get("datePosted", ""),
        "description":     "",
    }


class TekScraper(BaseScraper):
    source = "TEKsystems"
    agency = "TEKsystems"
    supports_httpx = True

    async def _scrape(self, keyword: str) -> list:
        kw_words = [w.lower() for w in keyword.split() if len(w) > 2]

        # 1. Fetch all sitemaps concurrently
        async with make_client(_HEADERS) as client:
            sitemap_resps = await asyncio.gather(
                *[client.get(u, timeout=15) for u in _SITEMAPS],
                return_exceptions=True,
            )

        # 2. Collect all job URLs from sitemaps
        all_urls: list[str] = []
        for resp in sitemap_resps:
            if isinstance(resp, Exception) or resp.status_code != 200:
                continue
            all_urls.extend(
                re.findall(
                    r'<loc>(https://careers\.teksystems\.com/us/en/job/[^<]+)</loc>',
                    resp.text,
                )
            )

        # 3. Filter by keyword match in the URL slug
        candidates = [u for u in all_urls if _slug_matches(u, kw_words)]
        # De-duplicate (same job in multiple sitemaps)
        seen: set[str] = set()
        unique_candidates: list[str] = []
        for u in candidates:
            slug = u.rsplit("/", 1)[-1]
            if slug not in seen:
                seen.add(slug)
                unique_candidates.append(u)

        # Cap at 30 pages to keep run time reasonable
        unique_candidates = unique_candidates[:30]

        if not unique_candidates:
            return []

        # 4. Fetch matched pages concurrently
        async with make_client(_HEADERS) as client:
            page_resps = await asyncio.gather(
                *[client.get(u, timeout=10) for u in unique_candidates],
                return_exceptions=True,
            )

        # 5. Extract JSON-LD structured data
        jobs = []
        for url, resp in zip(unique_candidates, page_resps):
            if isinstance(resp, Exception) or resp.status_code != 200:
                continue
            job = _extract_job(url, resp.text)
            if job:
                jobs.append(self.make_job(**job))

        return jobs
