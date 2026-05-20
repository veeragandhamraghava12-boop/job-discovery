"""
Job classifier and relevance scorer.
"""
import re
from datetime import datetime, timezone, timedelta
from typing import Optional

# ── Date-age gate ─────────────────────────────────────────────────────────────
# Jobs with a parseable date_posted older than this are rejected outright.
MAX_JOB_AGE_HOURS = 24

_MONTH_MAP = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}
_DATE_MONTH_RE = re.compile(
    r'(?P<mon>Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*'
    r'[\s,]+(?P<day>\d{1,2})[\s,]+(?P<yr>\d{4})',
    re.I,
)
_RELATIVE_RE = re.compile(
    r'(\d+)\s+(minute|hour|day|week)s?\s+ago', re.I
)
_TODAY_RE = re.compile(r'\btoday\b', re.I)
_YESTERDAY_RE = re.compile(r'\byesterday\b', re.I)


def _parse_date(raw: str) -> Optional[datetime]:
    """
    Parse any common date format into a UTC-aware datetime.
    Handles: ISO-8601, "Mon DD YYYY", relative ("2 hours ago", "today",
    "yesterday"), MM/DD/YYYY.  Returns None if unparseable.
    """
    if not raw:
        return None
    raw = raw.strip()
    now = datetime.now(timezone.utc)

    # Relative: "30 minutes ago", "2 hours ago", "3 days ago"
    m = _RELATIVE_RE.search(raw)
    if m:
        n, unit = int(m.group(1)), m.group(2).lower()
        if unit.startswith("minute"):
            return now - timedelta(minutes=n)
        if unit.startswith("hour"):
            return now - timedelta(hours=n)
        if unit.startswith("day"):
            return now - timedelta(days=n)
        if unit.startswith("week"):
            return now - timedelta(weeks=n)

    # Today / Yesterday
    if _TODAY_RE.search(raw):
        return now.replace(hour=0, minute=0, second=0, microsecond=0)
    if _YESTERDAY_RE.search(raw):
        return (now - timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)

    # ISO-8601 (with or without timezone / T separator)
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        pass

    # "Mon DD, YYYY" — "Apr 7, 2026" / "April 7 2026"
    m = _DATE_MONTH_RE.search(raw)
    if m:
        try:
            mon = _MONTH_MAP[m.group("mon").lower()[:3]]
            return datetime(int(m.group("yr")), mon, int(m.group("day")),
                            tzinfo=timezone.utc)
        except (ValueError, KeyError):
            pass

    # MM/DD/YYYY or YYYY-MM-DD without time — use end of day so yesterday's jobs aren't cut off
    for fmt in ("%m/%d/%Y", "%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(raw[:10], fmt).replace(
                hour=23, minute=59, second=59, tzinfo=timezone.utc
            )
        except ValueError:
            pass

    return None


def age_tier(job: dict) -> str:
    """Return 'fresh' (< 2h), 'recent' (< 24h), or 'old'."""
    raw = job.get("date_posted") or job.get("discovered_at") or ""
    dt = _parse_date(raw)
    if not dt:
        return "recent"
    age = datetime.now(timezone.utc) - dt
    if age <= timedelta(hours=2):
        return "fresh"
    if age <= timedelta(hours=24):
        return "recent"
    return "old"


# ── Track B signals ───────────────────────────────────────────────────────────
TRACK_B_SIGNALS: list[str] = [
    "llm", "rag", "bedrock", "genai", "generative ai", "langchain",
    "vector database", "embeddings", " mcp ", "openai", "prompt engineering",
    "huggingface", "hugging face", "fine-tuning", "finetuning",
    "anthropic", "claude", "gpt", "llama", "mistral",
]

# ── Title-level rejections ────────────────────────────────────────────────────
REJECT_TITLE_KEYWORDS: list[str] = [
    "staff engineer", "principal engineer", " director", " vp ",
    "vice president", " manager", "head of", "engineering manager",
    "distinguished engineer",
]

# ── Title must contain ≥1 of these ───────────────────────────────────────────
REQUIRED_TECH_SIGNALS: frozenset[str] = frozenset([
    "software",
    "full stack", "fullstack", "full-stack",
    "frontend", "front-end", "front end",
    "backend", "back-end", "back end",
    "java",
    "javascript", "typescript",
    "python",
    "node.js", "nodejs", " node ",
    "react", "angular", "vue",
    "aws", "azure", "gcp",
    "web developer", "web engineer",
    "api developer", "api engineer",
    "cloud engineer", "cloud developer",
    "llm", " rag ", "genai", "generative ai", "langchain",
    "machine learning", "deep learning", "ml engineer",
    "ai engineer", "applied ai",
    ".net", "dotnet", "c# developer",
    "devops", " sre ",
    "data engineer", "mlops",
    "mobile developer", " ios ", "android developer",
    "platform engineer", "site reliability",
])

GARBAGE_TITLE_PATTERNS: list[str] = [
    "job search services", "select country", "locationplus",
    "browse jobs", "search results", "no jobs found",
    "sign in to", "create account", "select state",
]

# ── Scoring weights ───────────────────────────────────────────────────────────
TARGET_A_ROLES: list[str] = [
    "full stack engineer", "full stack java developer",
    "fullstack engineer", "node.js developer", "nodejs developer",
    "backend developer", "java developer", "aws engineer",
    "react developer", "angular developer", "backend engineer",
    "software engineer", "software developer",
]
TARGET_B_ROLES: list[str] = [
    "full stack ai engineer", "genai engineer", "llm engineer",
    "rag engineer", "applied ai engineer", "ai engineer",
    "ml engineer", "machine learning engineer",
]
STACK_KEYWORDS: list[str] = [
    "typescript", "react", "node", "spring boot", "springboot",
    "aws", "kafka", "docker", "kubernetes", "k8s",
    "microservice", "graphql", "redis", "postgresql", "postgres",
    "mongodb", "terraform", "ci/cd", "rest api", "grpc",
]

_YOE_HIGH = re.compile(r"\b(10|1[1-9]|[2-9]\d)\+?\s*(?:years?|yrs?)", re.I)
_YOE_LOW  = re.compile(r"\b[0-3]\+?\s*(?:years?|yrs?)\s+(?:of\s+)?experience", re.I)
_YOE_5_9  = re.compile(r"\b[5-9]\+?\s*(?:years?|yrs?)", re.I)
_YOE_ANY  = re.compile(r"\b\d+\+?\s*(?:years?|yrs?)", re.I)
_RATE_HIGH = re.compile(r'\$(\d+)(?:\s*[-–]\s*\$?(\d+))?\s*/\s*h', re.I)


def should_reject(job: dict) -> bool:
    title = (job.get("job_title") or "").strip()
    title_lower = title.lower()
    description = (job.get("description") or "").lower()
    combined = f"{title_lower} {description}"

    if not title or len(title) > 200:
        return True
    for pat in GARBAGE_TITLE_PATTERNS:
        if pat in title_lower:
            return True
    if len((job.get("location") or "")) > 300:
        return True
    for kw in REJECT_TITLE_KEYWORDS:
        if kw in title_lower:
            return True
    if _YOE_HIGH.search(combined):
        return True
    if _YOE_LOW.search(combined):
        return True

    padded = f" {title_lower} "
    if not any(kw in padded for kw in REQUIRED_TECH_SIGNALS):
        return True

    # Date gate — reject if date is known and older than MAX_JOB_AGE_HOURS
    raw_date = job.get("date_posted") or ""
    if raw_date:
        posted = _parse_date(raw_date)
        if posted is not None:
            age = datetime.now(timezone.utc) - posted
            if age.total_seconds() > MAX_JOB_AGE_HOURS * 3600:
                return True

    return False


def classify(job: dict) -> dict:
    title = (job.get("job_title") or "").lower()
    description = (job.get("description") or "").lower()
    text = f" {title} {description} "

    matched = [s for s in TRACK_B_SIGNALS if s in text]
    if matched:
        confidence = 1.0 if len(matched) >= 3 else round(min(1.0, len(matched) * 0.34), 2)
        return {"track": "B", "confidence": confidence}
    return {"track": "A", "confidence": 1.0}


def score(job: dict, track: str = "A") -> float:
    """
    Weighted relevance score 0.0–1.0.
      +0.35  exact title match to target roles
      +0.25  stack keywords in description
      +0.20  remote or US-wide location
      +0.15  posted within 2 hours
      +0.05  salary >= $80/hr mentioned
    """
    title       = (job.get("job_title") or "").lower()
    description = (job.get("description") or "").lower()
    text        = f"{title} {description}"
    location    = (job.get("location") or "").lower()
    date_posted = job.get("date_posted") or job.get("discovered_at") or ""

    s = 0.0

    # +0.35 title matches a target role
    targets = TARGET_B_ROLES if track == "B" else TARGET_A_ROLES + TARGET_B_ROLES
    if any(role in title for role in targets):
        s += 0.35
    elif any(role in title for role in ["developer", "engineer"]):
        s += 0.15  # partial credit

    # +0.25 stack keywords in combined text
    stack_hits = sum(1 for kw in STACK_KEYWORDS if kw in text)
    s += min(0.25, stack_hits * 0.05)

    # +0.20 remote or US-wide
    if any(kw in location for kw in ("remote", "united states", "nationwide", "anywhere", ", us")):
        s += 0.20

    # +0.15 posted within 2 hours
    if date_posted:
        posted = _parse_date(date_posted)
        if posted:
            age = datetime.now(timezone.utc) - posted
            if age <= timedelta(hours=2):
                s += 0.15
            elif age <= timedelta(hours=12):
                s += 0.07

    # +0.05 salary >= $80/hr mentioned
    rate_min = job.get("rate_min")
    if rate_min and rate_min >= 80:
        s += 0.05
    else:
        m = _RATE_HIGH.search(text)
        if m:
            try:
                val = int(m.group(1))
                if val >= 80:
                    s += 0.05
            except (ValueError, TypeError):
                pass

    return round(min(1.0, s), 2)
