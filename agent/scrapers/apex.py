"""
Apex Systems scraper — httpx + BeautifulSoup.
Uses their SSR job search at /search-results-usa with GET params.
Results are rendered server-side in a table — no Playwright needed.
"""
from urllib.parse import quote_plus

from bs4 import BeautifulSoup

from .base import BaseScraper, make_client, BROWSER_HEADERS

APEX_BASE   = "https://www.apexsystems.com"
APEX_SEARCH = APEX_BASE + "/search-results-usa?catalogcode=USA&address=&radius=50&page={page}&rows=25&query={kw}&remote=&sort=lastposteddesc"


class ApexScraper(BaseScraper):
    source = "Apex"
    agency = "Apex Systems"
    supports_httpx = True

    async def _scrape(self, keyword: str) -> list:
        headers = {**BROWSER_HEADERS, "Referer": f"{APEX_BASE}/search-results-usa"}
        jobs, seen = [], set()

        async with make_client(headers) as client:
            for page in (1, 2):
                url = APEX_SEARCH.format(kw=quote_plus(keyword), page=page)
                try:
                    resp = await client.get(url, timeout=15)
                    resp.raise_for_status()
                except Exception:
                    break

                page_jobs = self._parse(resp.text)
                if not page_jobs:
                    break  # no results on this page, stop

                for j in page_jobs:
                    if j["job_url"] not in seen:
                        seen.add(j["job_url"])
                        jobs.append(j)

        return jobs

    def _parse(self, html: str) -> list:
        soup = BeautifulSoup(html, "lxml")
        block = soup.find(id="block-apexjobs")
        if not block:
            return []

        jobs = []
        # Results are in a table: Job Title | City | State | Date Posted
        rows = block.select("table tr")
        for row in rows:
            cells = row.find_all("td")
            if len(cells) < 3:
                continue  # skip header row (uses th)

            title_cell = cells[0]
            a = title_cell.find("a")
            if not a:
                continue

            title = a.get_text(strip=True)
            href  = a.get("href", "")
            if not href:
                continue
            job_url = href if href.startswith("http") else APEX_BASE + href

            city        = cells[1].get_text(strip=True) if len(cells) > 1 else ""
            state       = cells[2].get_text(strip=True) if len(cells) > 2 else ""
            date_posted = cells[3].get_text(strip=True) if len(cells) > 3 else ""
            location    = ", ".join(filter(None, [city, state])) or "United States"

            jobs.append(self.make_job(
                job_title       = title,
                company         = "Apex Systems",
                location        = location,
                job_url         = job_url,
                employment_type = "Contract",
                date_posted     = date_posted,
                description     = "",
            ))

        return jobs
