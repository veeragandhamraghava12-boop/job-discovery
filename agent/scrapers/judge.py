"""
Judge Group scraper.
Strategy: httpx first (their HTML is partially SSR), then Playwright.
Anchors strictly on /jobs/{slug} links to avoid scraping form elements.
"""
import re
from urllib.parse import quote_plus, urljoin
from bs4 import BeautifulSoup
from .base import BaseScraper, make_client, fetch_with_playwright, BROWSER_HEADERS

JUDGE_BASE = "https://www.judge.com"
_JOB_RE    = re.compile(r"/jobs/[a-z0-9][a-z0-9\-]+", re.I)


class JudgeScraper(BaseScraper):
    source = "Judge"
    agency = "The Judge Group"

    async def _scrape(self, keyword: str) -> list:
        url = (
            f"{JUDGE_BASE}/jobs"
            f"?keyword={quote_plus(keyword)}&category=technology&jobType=contract"
        )
        # Try httpx first — faster and avoids Playwright overhead
        try:
            headers = {**BROWSER_HEADERS, "Referer": f"{JUDGE_BASE}/"}
            async with make_client(headers) as client:
                resp = await client.get(url)
                resp.raise_for_status()
            jobs = self._parse(resp.text)
            if jobs:
                return jobs
        except Exception:
            pass

        # Playwright fallback
        html = await fetch_with_playwright(
            url,
            wait_selector=f"a[href*='/jobs/']",
            wait_seconds=3,
            scroll=True,
        )
        return self._parse(html)

    def _parse(self, html: str) -> list:
        soup = BeautifulSoup(html, "lxml")
        jobs, seen = [], set()

        for a in soup.find_all("a", href=_JOB_RE):
            href = a.get("href", "")
            full = href if href.startswith("http") else urljoin(JUDGE_BASE, href)
            if full in seen:
                continue
            seen.add(full)

            title = a.get_text(strip=True)
            if not title or len(title) > 200:
                continue
            # Skip nav/footer links that look like job URLs but aren't titles
            if title.lower() in ("apply", "view job", "more", "details", "jobs"):
                continue

            card        = a.find_parent(["li", "article", "div", "tr"])
            company_el  = card.select_one("[class*='company'],[class*='client'],[class*='employer']") if card else None
            location_el = card.select_one("[class*='location'],[class*='city']")                     if card else None
            date_el     = card.select_one("time,[class*='date'],[class*='posted']")                  if card else None

            jobs.append(self.make_job(
                job_title       = title,
                company         = company_el.get_text(strip=True)  if company_el  else "",
                location        = location_el.get_text(strip=True) if location_el else "United States",
                job_url         = full,
                employment_type = "Contract",
                date_posted     = (date_el.get("datetime") or date_el.get_text(strip=True)) if date_el else "",
                description     = "",
            ))
        return jobs
