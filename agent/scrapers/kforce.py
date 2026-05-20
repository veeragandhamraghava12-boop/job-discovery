"""
Kforce scraper — direct Azure Cognitive Search API (no Playwright needed).
API key extracted from their front-end JS.
"""
from datetime import datetime, timezone
from .base import BaseScraper, make_client

AZURE_URL   = "https://kforcewebeast.search.windows.net/indexes/kforcewebjobentity/docs/search"
AZURE_VER   = "2016-09-01"
AZURE_KEY   = "1603E4DC4C87A8E41D6BBDE4EEA4EFB7"
JOB_DETAIL  = "https://www.kforce.com/find-work/jobs/{ref}/"


class KforceScraper(BaseScraper):
    source = "Kforce"
    agency = "Kforce"
    supports_httpx = True

    async def _scrape(self, keyword: str) -> list:
        headers = {
            "api-key":      AZURE_KEY,
            "Content-Type": "application/json",
        }
        body = {
            "count":        True,
            "select":       "Title,Id,PostDate,City,State,ApplyUrl,TypeCode,ReferenceCode,Remote",
            "filter":       "TypeCode eq 'Contract'",
            "queryType":    "simple",
            "search":       keyword,
            "searchFields": "Title,Responsibilities,Skills,City,State",
            "searchMode":   "any",
            "top":          25,
            "orderby":      "PostDate desc",
        }
        async with make_client(headers) as client:
            resp = await client.post(
                f"{AZURE_URL}?api-version={AZURE_VER}",
                json=body,
                timeout=20,
            )
            resp.raise_for_status()
            data = resp.json()

        jobs = []
        for item in data.get("value", []):
            ref     = item.get("ReferenceCode") or item.get("Id") or ""
            apply   = item.get("ApplyUrl") or JOB_DETAIL.format(ref=ref)
            city    = item.get("City") or ""
            state   = item.get("State") or ""
            location = f"{city}, {state}".strip(", ") or "United States"
            is_remote = item.get("Remote", False)
            if is_remote:
                location = f"Remote — {location}" if location else "Remote"

            post_date = item.get("PostDate") or ""
            jobs.append(self.make_job(
                job_title       = item.get("Title", ""),
                company         = "Kforce",
                location        = location,
                job_url         = apply,
                employment_type = "Contract",
                date_posted     = post_date,
                description     = "",
            ))
        return jobs
