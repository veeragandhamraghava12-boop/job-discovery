"""
LinkedIn scraper.
Strategy: LinkedIn exposes an unauthenticated guest-jobs HTML endpoint — pure httpx.
Falls back to Playwright if guest API is rate-limited.
"""
from urllib.parse import quote_plus
from bs4 import BeautifulSoup
from .base import BaseScraper, make_client, fetch_with_playwright, BROWSER_HEADERS

LI_GUEST = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
LI_BASE  = "https://www.linkedin.com"
LI_JOBS  = "https://www.linkedin.com/jobs/search/"


class LinkedInScraper(BaseScraper):
    source = "LinkedIn"
    agency = "LinkedIn"
    supports_httpx = True

    async def _scrape(self, keyword: str) -> list:
        try:
            jobs = await self._guest_api(keyword)
            if jobs:
                return jobs
        except Exception:
            pass
        return await self._playwright(keyword)

    async def _guest_api(self, keyword: str) -> list:
        params = {
            "keywords": keyword,
            "location": "United States",
            "f_JT":  "C",       # Contract
            "f_WT":  "2",       # Remote
            "f_TPR": "r86400",  # Posted in last 24 hours
            "start": "0",
            "count": "25",
            "sortBy": "DD",     # date descending
        }
        headers = {
            **BROWSER_HEADERS,
            "Referer": "https://www.linkedin.com/jobs/",
            "Accept": "text/html, */*; q=0.01",
            "X-Requested-With": "XMLHttpRequest",
        }
        async with make_client(headers) as client:
            resp = await client.get(LI_GUEST, params=params)
            resp.raise_for_status()
        return self._parse(resp.text)

    async def _playwright(self, keyword: str) -> list:
        url = (
            f"{LI_JOBS}?keywords={quote_plus(keyword)}"
            "&location=United+States&f_JT=C&f_WT=2&sortBy=DD"
        )
        html = await fetch_with_playwright(
            url,
            wait_selector=".job-search-card, .base-card",
            wait_seconds=3,
        )
        return self._parse(html)

    def _parse(self, html: str) -> list:
        soup = BeautifulSoup(html, "lxml")
        jobs = []
        for card in soup.select("li, .job-search-card, .base-card"):
            title_el   = card.select_one(".base-search-card__title, h3[class*='title']")
            company_el = card.select_one(
                ".base-search-card__subtitle, h4.base-search-card__subtitle, "
                "a.hidden-nested-link"
            )
            location_el = card.select_one(
                ".job-search-card__location, .base-search-card__metadata span"
            )
            link_el    = card.select_one("a.base-card__full-link, a[href*='/jobs/view/']")
            time_el    = card.select_one("time")

            if not title_el or not link_el:
                continue

            raw_url = link_el.get("href", "").split("?")[0]
            if not raw_url.startswith("http"):
                raw_url = LI_BASE + raw_url

            jobs.append(self.make_job(
                job_title       = title_el.get_text(strip=True),
                company         = company_el.get_text(strip=True)  if company_el  else "",
                location        = location_el.get_text(strip=True) if location_el else "Remote",
                job_url         = raw_url,
                employment_type = "Contract",
                date_posted     = time_el.get("datetime", "") if time_el else "",
                description     = "",
            ))
        return jobs
