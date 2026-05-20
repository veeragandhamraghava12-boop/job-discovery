"""
Dice.com scraper.
API is 403-blocked, so we use Playwright with postedDate=ONE (past 24 hours)
to ensure only fresh jobs are returned at the source level.
"""
from urllib.parse import quote_plus
from bs4 import BeautifulSoup
from .base import BaseScraper, fetch_with_playwright

DICE_SEARCH = "https://www.dice.com/jobs"

# Date texts Dice shows on cards — only accept if within 24 hours
_FRESH_DATE_WORDS = (
    "just posted", "today", "hour", "minute", "second",
)


class DiceScraper(BaseScraper):
    source = "Dice"
    agency = "Dice"
    supports_httpx = False  # API is 403 — Playwright only

    async def _scrape(self, keyword: str) -> list:
        url = (
            f"{DICE_SEARCH}?q={quote_plus(keyword)}"
            "&employment-type=CONTRACTS"
            "&location=United+States"
            "&sort=-date"
            "&postedDate=ONE"   # Dice filter: posted in last 24 hours
        )
        html = await fetch_with_playwright(
            url,
            wait_selector='[data-testid="job-card"]',
            wait_seconds=4,
        )
        return self._parse(html)

    def _parse(self, html: str) -> list:
        soup = BeautifulSoup(html, "lxml")
        jobs = []

        for card in soup.select('[data-testid="job-card"]'):
            # Title + URL
            title_el = card.select_one('[data-testid="job-search-job-detail-link"]')
            if not title_el:
                continue
            title = title_el.get_text(strip=True)
            href  = title_el.get("href", "")
            if not href.startswith("http"):
                href = f"https://www.dice.com{href}"

            # Company — p.mb-0 inside the logo span
            company_el = card.select_one("p.mb-0, p.line-clamp-2")
            company    = company_el.get_text(strip=True) if company_el else ""

            # Location & date — inside span.inline-flex.h-5
            loc_span = card.select_one("span.inline-flex.h-5")
            if loc_span:
                ps = loc_span.select("p")
                location    = ps[0].get_text(strip=True) if len(ps) > 0 else "United States"
                date_posted = ps[1].get_text(strip=True) if len(ps) > 1 else "today"
            else:
                location    = "United States"
                date_posted = "today"

            # Extra guard: skip card if date text suggests > 1 day
            date_lower = date_posted.lower()
            if date_lower and not any(w in date_lower for w in _FRESH_DATE_WORDS):
                # e.g. "2 days ago", "3 days ago" — skip
                if "day" in date_lower or "week" in date_lower or "month" in date_lower:
                    continue

            jobs.append(self.make_job(
                job_title       = title,
                company         = company,
                location        = location,
                job_url         = href,
                employment_type = "Contract",
                date_posted     = date_posted if date_posted else "today",
                description     = "",
            ))
        return jobs
