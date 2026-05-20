"""
Motion Recruitment scraper — Playwright (JS-rendered site).
"""
import re
from urllib.parse import quote_plus, urljoin
from bs4 import BeautifulSoup
from .base import BaseScraper, fetch_with_playwright

MOTION_BASE = "https://motionrecruitment.com"
_JOB_RE     = re.compile(r"/jobs?/[a-z0-9\-]", re.I)


class MotionScraper(BaseScraper):
    source = "Motion"
    agency = "Motion Recruitment"

    async def _scrape(self, keyword: str) -> list:
        url = (
            f"{MOTION_BASE}/tech-jobs"
            f"?search={quote_plus(keyword)}&employment_type=contract"
        )
        html = await fetch_with_playwright(
            url,
            wait_selector="a[href*='/job'], [class*='job-card'], article",
            wait_seconds=3,
        )
        return self._parse(html)

    def _parse(self, html: str) -> list:
        soup = BeautifulSoup(html, "lxml")
        jobs, seen = [], set()

        for a in soup.find_all("a", href=_JOB_RE):
            href = a.get("href", "")
            full = href if href.startswith("http") else urljoin(MOTION_BASE, href)
            if full in seen:
                continue
            seen.add(full)

            title = a.get_text(strip=True)
            if not title:
                h = a.find(["h2", "h3", "h4"])
                title = h.get_text(strip=True) if h else ""
            if not title or len(title) > 200:
                continue

            card        = a.find_parent(["li", "article", "div"])
            company_el  = card.select_one("[class*='company'],[class*='employer']") if card else None
            location_el = card.select_one("[class*='location'],[class*='city']")    if card else None
            date_el     = card.select_one("time,[class*='date']")                  if card else None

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
