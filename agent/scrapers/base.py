import asyncio
from abc import ABC, abstractmethod
from urllib.parse import urlparse
import httpx

BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": (
        "text/html,application/xhtml+xml,application/xml;"
        "q=0.9,image/avif,image/webp,*/*;q=0.8"
    ),
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "gzip, deflate, br",
    "DNT": "1",
    "Connection": "keep-alive",
}

JSON_HEADERS = {**BROWSER_HEADERS, "Accept": "application/json, text/plain, */*"}


def make_client(headers: dict = BROWSER_HEADERS, timeout: int = 20) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        headers=headers, timeout=timeout,
        follow_redirects=True, http2=False,
    )


# ── Shared Playwright browser ─────────────────────────────────────────────────
class _BrowserManager:
    """One Chromium instance, max 4 concurrent pages (semaphore-guarded)."""

    def __init__(self, max_concurrent: int = 4):
        self._lock      = asyncio.Lock()
        self._sem       = asyncio.Semaphore(max_concurrent)
        self._pw        = None
        self._browser   = None

    async def get_browser(self):
        async with self._lock:
            if self._browser is None:
                from playwright.async_api import async_playwright
                self._pw      = await async_playwright().start()
                self._browser = await self._pw.chromium.launch(
                    headless=True,
                    args=["--no-sandbox", "--disable-dev-shm-usage",
                          "--disable-blink-features=AutomationControlled"],
                )
        return self._browser

    async def new_page(self):
        browser = await self.get_browser()
        context = await browser.new_context(
            user_agent=BROWSER_HEADERS["User-Agent"],
            locale="en-US",
            viewport={"width": 1280, "height": 800},
            extra_http_headers={"Accept-Language": "en-US,en;q=0.9"},
        )
        page = await context.new_page()
        # Remove webdriver flag
        await page.add_init_script(
            "Object.defineProperty(navigator,'webdriver',{get:()=>undefined})"
        )
        return page

    async def close(self):
        async with self._lock:
            if self._browser:
                await self._browser.close()
                self._browser = None
            if self._pw:
                await self._pw.stop()
                self._pw = None


browser_manager = _BrowserManager(max_concurrent=4)


async def fetch_with_playwright(
    url: str,
    wait_selector: str | None = None,
    wait_seconds: float = 3.0,
    scroll: bool = True,
) -> str:
    """
    Fetch a URL using the shared Chromium browser.
    Semaphore-limited to 4 concurrent pages.
    """
    async with browser_manager._sem:
        page = await browser_manager.new_page()
        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=30_000)
            if wait_selector:
                try:
                    await page.wait_for_selector(wait_selector, timeout=7_000)
                except Exception:
                    pass
            if scroll:
                # Trigger lazy-loaded content
                await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                await asyncio.sleep(0.5)
                await page.evaluate("window.scrollTo(0, 0)")
            await asyncio.sleep(wait_seconds)
            return await page.content()
        finally:
            await page.context.close()


# ── Job validation ────────────────────────────────────────────────────────────
_GARBAGE_TITLE_FRAGS = (
    "job search services", "select country", "locationplus",
    "plusminus", "browse jobs", "search results", "no jobs found",
    "sign in to", "create account", "select state",
)


def is_valid_job(job: dict) -> bool:
    title = (job.get("job_title") or "").strip()
    url   = (job.get("job_url")   or "").strip()
    loc   = (job.get("location")  or "")

    if not title or not url:
        return False
    if len(title) > 200:
        return False
    title_l = title.lower()
    if any(f in title_l for f in _GARBAGE_TITLE_FRAGS):
        return False
    if not url.startswith("http"):
        return False

    # Reject bare search-page URLs (no real job ID in path)
    path = urlparse(url).path.rstrip("/")
    if path in ("", "/jobs", "/tech-jobs", "/find-work/search-jobs",
                "/en/search", "/search", "/careers"):
        return False

    if len(loc) > 300:
        return False

    return True


# ── Base scraper ──────────────────────────────────────────────────────────────
class BaseScraper(ABC):
    source: str = ""
    agency: str = ""
    # Set True in subclasses that can work without Playwright
    supports_httpx: bool = False

    async def scrape(self, keyword: str) -> list:
        try:
            raw   = await self._scrape(keyword)
            valid = [j for j in raw if is_valid_job(j)]
            print(f"  [{self.source}] '{keyword}' → {len(valid)}/{len(raw)} valid")
            return valid
        except Exception as exc:
            print(f"  [{self.source}] ERROR '{keyword}': {exc}")
            return []

    @abstractmethod
    async def _scrape(self, keyword: str) -> list:
        ...

    def make_job(self, **kwargs) -> dict:
        return {"source": self.source, "agency": self.agency, **kwargs}
