"""
Insight Global scraper — direct httpx (no Playwright needed).
Their ASP.NET job board serves search results server-side at /find_a_job/.
We then fetch each job page to extract the post date (div.nowrap).
"""
import asyncio
import re
from urllib.parse import quote_plus, urljoin

from bs4 import BeautifulSoup

from .base import BaseScraper, make_client, BROWSER_HEADERS

INSIGHT_BASE = "https://jobs.insightglobal.com"
SEARCH_URL   = f"{INSIGHT_BASE}/find_a_job/"

_DATE_RE = re.compile(
    r'(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\w*\s+\d{1,2},\s+\d{4}',
    re.I,
)


class InsightScraper(BaseScraper):
    source = "Insight"
    agency = "Insight Global"
    supports_httpx = True

    async def _scrape(self, keyword: str) -> list:
        params = f"?srch={quote_plus(keyword)}&rd=Distance&remote=true"
        url    = SEARCH_URL + params

        headers = {**BROWSER_HEADERS, "Referer": INSIGHT_BASE + "/"}

        try:
            async with make_client(headers) as client:
                resp = await client.get(url, timeout=15)
                resp.raise_for_status()
        except Exception:
            return []

        # Get job URLs from the search results page
        hrefs = list(dict.fromkeys(
            re.findall(r'/jobs/find_a_job/[^"\'<\s]+', resp.text)
        ))
        hrefs = hrefs[:15]  # cap to 15 to avoid too many requests

        if not hrefs:
            return []

        # Fetch each job page concurrently to get the post date
        full_urls = [urljoin(INSIGHT_BASE, h) for h in hrefs]
        try:
            async with make_client(headers) as client:
                pages = await asyncio.gather(
                    *[client.get(u, timeout=10) for u in full_urls],
                    return_exceptions=True,
                )
        except Exception:
            pages = []

        jobs = []
        for href, full_url, page_resp in zip(hrefs, full_urls, pages):
            if isinstance(page_resp, Exception) or page_resp.status_code != 200:
                continue

            # Skip non-job slugs
            if any(x in href for x in ("/blog/", "/news/", "/resources/",
                                        "/registration", "/login")):
                continue

            # Extract post date from div.nowrap
            page_soup = BeautifulSoup(page_resp.text, "lxml")
            date_posted = ""
            nowrap = page_soup.find(class_="nowrap")
            if nowrap:
                m = _DATE_RE.search(nowrap.get_text())
                if m:
                    date_posted = m.group(0)

            # Also try to get the title from the page H1
            h1 = page_soup.find("h1")
            page_title = h1.get_text(strip=True) if h1 else ""

            # Fall back to deriving title from URL slug
            parts = href.strip("/").split("/")
            # parts: ['jobs', 'find_a_job', state, city, title-slug, job-id]
            slug_title = parts[4].replace("-", " ").title() if len(parts) > 4 else ""
            title = page_title or slug_title
            if not title or len(title) > 200:
                continue

            state_raw = parts[2].replace("-", " ").title() if len(parts) > 2 else ""
            city_raw  = parts[3].replace("-", " ").title() if len(parts) > 3 else ""
            location  = f"{city_raw}, {state_raw}".strip(", ") or "United States"

            jobs.append(self.make_job(
                job_title       = title,
                company         = "Insight Global",
                location        = location,
                job_url         = full_url,
                employment_type = "Contract",
                date_posted     = date_posted,
                description     = "",
            ))

        return jobs
