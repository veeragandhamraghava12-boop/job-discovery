"""
Indeed scraper.
Strategy: httpx with realistic headers first; Playwright fallback.
Indeed returns jobs sorted by date with fromage=1 (last 24h).
"""
from urllib.parse import quote_plus
from bs4 import BeautifulSoup
from .base import BaseScraper, make_client, fetch_with_playwright, BROWSER_HEADERS

INDEED_BASE = "https://www.indeed.com"


class IndeedScraper(BaseScraper):
    source = "Indeed"
    agency = "Indeed"

    async def _scrape(self, keyword: str) -> list:
        url = (
            f"{INDEED_BASE}/jobs"
            f"?q={quote_plus(keyword)}&l=Remote"
            f"&jt=contract&fromage=1&sort=date"
        )
        try:
            async with make_client({
                **BROWSER_HEADERS,
                "Referer": "https://www.indeed.com/",
            }) as client:
                resp = await client.get(url)
                resp.raise_for_status()
                jobs = self._parse(resp.text, url)
                if jobs:
                    return jobs
        except Exception:
            pass

        html = await fetch_with_playwright(
            url,
            wait_selector="[data-jk], .job_seen_beacon",
            wait_seconds=3,
        )
        return self._parse(html, url)

    def _parse(self, html: str, fallback_url: str) -> list:
        soup = BeautifulSoup(html, "lxml")
        jobs = []
        for card in soup.select("[data-jk], .job_seen_beacon, .tapItem")[:25]:
            title_el = card.select_one(
                "h2.jobTitle span[title], h2.jobTitle span[aria-label], "
                "h2.jobTitle a span, h2 a span"
            )
            company_el  = card.select_one("[data-testid='company-name'], .companyName")
            location_el = card.select_one("[data-testid='text-location'], .companyLocation")
            link_el     = card.select_one("h2.jobTitle a, a[data-jk]")
            date_el     = card.select_one(".date, span.date, [class*='date']")

            if not title_el:
                continue

            href = (link_el.get("href") or "") if link_el else ""
            if href.startswith("/"):
                href = f"{INDEED_BASE}{href}"
            jk = card.get("data-jk") or ""
            if not href and jk:
                href = f"{INDEED_BASE}/viewjob?jk={jk}"

            jobs.append(self.make_job(
                job_title       = title_el.get_text(strip=True),
                company         = company_el.get_text(strip=True)  if company_el  else "",
                location        = location_el.get_text(strip=True) if location_el else "Remote",
                job_url         = href or fallback_url,
                employment_type = "Contract",
                date_posted     = date_el.get_text(strip=True) if date_el else "",
                description     = "",
            ))
        return jobs
