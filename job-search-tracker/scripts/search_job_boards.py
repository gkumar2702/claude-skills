#!/usr/bin/env python3
"""List open roles from companies' public job-board APIs, filtered by title and location.

Supported boards (all public, no login): Greenhouse, Lever, Ashby, SmartRecruiters.
Give the boards in a file, one per line as `provider:slug`, for example:

    greenhouse:stripe
    lever:meesho
    ashby:headout
    smartrecruiters:Grab

Lines starting with # are ignored. Find a company's slug in its careers URL
(job-boards.greenhouse.io/<slug>, jobs.lever.co/<slug>, jobs.ashbyhq.com/<slug>,
jobs.smartrecruiters.com/<slug>).

Usage:
  python3 scripts/search_job_boards.py --boards boards.txt --location "Bengaluru|Bangalore"
  python3 scripts/search_job_boards.py --boards boards.txt --location Pune \\
      --include "data scien|analytics" --details --skip-file tracker_links.txt

Output: one tab-separated line per role (provider, company, title, location,
posted, url; with --details also years and a requirements excerpt), or JSON
with --json. "posted" is the first-published date where the board gives one,
otherwise the created or last-updated date. Boards that fail, return an
unexpected response or have no postings are listed on stderr.

Requests go one at a time with --delay seconds between them. HTTP 429 and 5xx
responses are retried twice, honouring Retry-After.

Exit codes: 0 = ran (even with no matches), 2 = bad arguments or boards file.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass
from pathlib import Path

USER_AGENT = "job-search-tracker-skill/1.1 (+https://github.com/gkumar2702/job-search-tracker-skill)"
PROVIDERS = ("greenhouse", "lever", "ashby", "smartrecruiters")
SMARTRECRUITERS_PAGE = 100
MAX_PAGES = 20  # 2,000 postings per SmartRecruiters company is plenty for one search
RETRY_STATUSES = {429, 500, 502, 503, 504}
MAX_RETRIES = 2

DEFAULT_INCLUDE = (r"data scien|analytic|data analyst|product analyst|insight|decision scien|"
                   r"business intelligence|\bBI\b|experimentation|business analyst")
DEFAULT_EXCLUDE = (r"intern\b|internship|junior|trainee|apprentice|graduate|engineer|developer|"
                   r"architect|\bsales\b|recruit")

YEARS = re.compile(r"\b\d{1,2}\s*(?:\+|-|–|to)?\s*\d{0,2}\s*\+?\s*years?\b", re.I)
# Tried in order: the specific headings first, so phrases such as "you have"
# in a company intro don't win over a later "Minimum requirements".
REQ_HEADINGS = [re.compile(p, re.I) for p in (
    r"minimum (requirements|qualifications)|basic qualifications|required qualifications",
    r"what you.ll need|what you will need|what we.re looking for|must[- ]haves?",
    r"requirements|qualifications",
    r"who you are|you have|you bring",
)]


@dataclass
class Job:
    provider: str
    company: str
    title: str
    location: str
    url: str
    posted: str = ""
    job_id: str = ""
    years: str = ""
    requirements: str = ""

    def __post_init__(self) -> None:
        # Boards return stray whitespace in names and locations ("InMobi ").
        for name in ("company", "title", "location", "url", "job_id"):
            setattr(self, name, re.sub(r"\s+", " ", str(getattr(self, name) or "")).strip())


def to_text(markup: str | None) -> str:
    """HTML (possibly entity-escaped) to plain text on one line."""
    text = html.unescape(markup or "")
    text = re.sub(r"<br\s*/?>|</p>|</li>|</h\d>", " \n", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def extract_years(text: str, limit: int = 3) -> str:
    """The first few distinct 'N+ years' / 'N-M years' phrases."""
    seen: list[str] = []
    for match in YEARS.findall(text):
        phrase = re.sub(r"\s+", " ", match.strip())
        if phrase not in seen:
            seen.append(phrase)
        if len(seen) == limit:
            break
    return ", ".join(seen)


def requirements_excerpt(text: str, length: int = 600) -> str:
    """Text from the first requirements-style heading, or the start if none."""
    start = 0
    for rank, pattern in enumerate(REQ_HEADINGS):
        matches = list(pattern.finditer(text))
        if matches:
            # For "minimum requirements" take the last mention: boards such as
            # Stripe's refer to it in a sentence before the actual heading.
            start = (matches[-1] if rank == 0 else matches[0]).start()
            break
    return text[start:start + length].strip()


# --- Parsers: provider JSON -> list[Job]. Kept free of network calls for testing.

def parse_greenhouse(slug: str, data: dict) -> list[Job]:
    jobs = []
    for item in data.get("jobs", []) or []:
        jobs.append(Job(
            provider="greenhouse", company=item.get("company_name") or slug, title=item.get("title", ""),
            location=(item.get("location") or {}).get("name", ""), url=item.get("absolute_url", ""),
            posted=(item.get("first_published") or item.get("updated_at") or "")[:10],
            job_id=str(item.get("id", "")),
        ))
    return jobs


def parse_lever(slug: str, data: list) -> list[Job]:
    if not isinstance(data, list):
        raise ValueError("expected a list of postings")
    jobs = []
    for item in data:
        categories = item.get("categories") or {}
        locations = categories.get("allLocations") or [categories.get("location") or ""]
        created = item.get("createdAt")
        posted = time.strftime("%Y-%m-%d", time.gmtime(created / 1000)) if isinstance(created, (int, float)) else ""
        jobs.append(Job(
            provider="lever", company=slug, title=item.get("text", ""),
            location="; ".join(l for l in locations if l), url=item.get("hostedUrl", ""),
            posted=posted, job_id=str(item.get("id", "")),
        ))
    return jobs


def parse_ashby(slug: str, data: dict) -> list[Job]:
    jobs = []
    for item in data.get("jobs", []) or []:
        if item.get("isListed") is False:
            continue
        places = [item.get("location") or ""]
        places += [s.get("location", "") for s in item.get("secondaryLocations") or []]
        jobs.append(Job(
            provider="ashby", company=slug, title=item.get("title", ""),
            location="; ".join(p for p in places if p), url=item.get("jobUrl", ""),
            posted=(item.get("publishedAt") or "")[:10], job_id=str(item.get("id", "")),
        ))
    return jobs


def parse_smartrecruiters(slug: str, data: dict) -> list[Job]:
    jobs = []
    for item in data.get("content", []) or []:
        loc = item.get("location") or {}
        place = loc.get("fullLocation") or ", ".join(
            x for x in (loc.get("city"), loc.get("region"), loc.get("country")) if x)
        jobs.append(Job(
            provider="smartrecruiters", company=(item.get("company") or {}).get("name") or slug,
            title=item.get("name", ""),
            location=place, url=f"https://jobs.smartrecruiters.com/{slug}/{item.get('id', '')}",
            posted=(item.get("releasedDate") or "")[:10], job_id=str(item.get("id", "")),
        ))
    return jobs


PARSERS = {
    "greenhouse": parse_greenhouse,
    "lever": parse_lever,
    "ashby": parse_ashby,
    "smartrecruiters": parse_smartrecruiters,
}


def list_url(provider: str, slug: str) -> str:
    return {
        "greenhouse": f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs",
        "lever": f"https://api.lever.co/v0/postings/{slug}?mode=json",
        "ashby": f"https://api.ashbyhq.com/posting-api/job-board/{slug}",
        "smartrecruiters": f"https://api.smartrecruiters.com/v1/companies/{slug}/postings?limit={SMARTRECRUITERS_PAGE}",
    }[provider]


def fetch_board(provider: str, slug: str, fetch: Callable, delay: float = 0.0):
    """The board's list response. SmartRecruiters pages are merged into one {"content": [...]}."""
    data = fetch(list_url(provider, slug))
    if provider != "smartrecruiters":
        return data
    content = list(data.get("content") or [])
    total = int(data.get("totalFound") or 0)
    page = 1
    while len(content) < total and page < MAX_PAGES:
        time.sleep(delay)
        more = fetch(f"{list_url(provider, slug)}&offset={page * SMARTRECRUITERS_PAGE}").get("content") or []
        if not more:
            break
        content += more
        page += 1
    return {"content": content, "totalFound": total}


def detail_text(provider: str, data) -> str:
    """Plain-text job description from a provider's detail response."""
    if provider == "greenhouse":
        return to_text(data.get("content"))
    if provider == "lever":
        parts = [to_text(data.get("description"))]
        for block in data.get("lists") or []:
            parts.append(to_text(block.get("text")) + ": " + to_text(block.get("content")))
        parts.append(to_text(data.get("additional")))
        return " ".join(p for p in parts if p)
    if provider == "ashby":
        return to_text(data.get("descriptionHtml")) or (data.get("descriptionPlain") or "")
    if provider == "smartrecruiters":
        sections = ((data.get("jobAd") or {}).get("sections") or {})
        return " ".join(to_text((sections.get(k) or {}).get("text"))
                        for k in ("jobDescription", "qualifications", "additionalInformation"))
    return ""


def detail_url(provider: str, slug: str, job: Job) -> str | None:
    if provider == "greenhouse":
        return f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs/{job.job_id}?content=true"
    if provider == "lever":
        return f"https://api.lever.co/v0/postings/{slug}/{job.job_id}"
    if provider == "smartrecruiters":
        return f"https://api.smartrecruiters.com/v1/companies/{slug}/postings/{job.job_id}"
    return None  # Ashby's list response already includes each description.


def normalize_url(url: str) -> str:
    return url.strip().rstrip("/").lower()


def build_skip(entries: Iterable[str]) -> tuple[set[str], set[str]]:
    """Split skip entries into exact URLs and ID tokens.

    An entry can be a URL ("https://jobs.lever.co/acme/1a2b..."), a bare ID
    ("7813411"), or a tracker cell such as "Greenhouse 7813411". IDs are
    compared whole, so "11" never hides job "112".
    """
    urls: set[str] = set()
    tokens: set[str] = set()
    for entry in entries:
        entry = entry.strip()
        if not entry:
            continue
        if re.match(r"https?://", entry, re.I):
            urls.add(normalize_url(entry))
        tokens.update(t.lower() for t in re.findall(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*", entry))
    return urls, tokens


def is_skipped(job: Job, skip: tuple[set[str], set[str]]) -> bool:
    urls, tokens = skip
    return normalize_url(job.url) in urls or (bool(job.job_id) and job.job_id.lower() in tokens)


def filter_jobs(jobs: list[Job], include: str, exclude: str, location: str,
                skip: tuple[set[str], set[str]] | None = None) -> list[Job]:
    inc = re.compile(include, re.I)
    exc = re.compile(exclude, re.I) if exclude else None
    loc = re.compile(location, re.I) if location else None
    skip = skip or (set(), set())
    kept = []
    for job in jobs:
        if not inc.search(job.title) or (exc and exc.search(job.title)):
            continue
        if loc and not loc.search(job.location):
            continue
        if is_skipped(job, skip):
            continue
        kept.append(job)
    return kept


def read_boards(path: Path) -> list[tuple[str, str]]:
    boards = []
    for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        provider, sep, slug = line.partition(":")
        provider = provider.strip().lower()
        if not sep or provider not in PROVIDERS or not slug.strip():
            raise ValueError(f"{path}:{number}: expected provider:slug with provider in {', '.join(PROVIDERS)}, "
                             f"got {raw.strip()!r}")
        boards.append((provider, slug.strip()))
    return boards


def retry_wait(error: urllib.error.HTTPError, attempt: int) -> float:
    """Seconds to wait before retrying: Retry-After if it is a number, else 2, 4, ..."""
    header = error.headers.get("Retry-After") if error.headers is not None else None
    return float(header) if header and header.strip().isdigit() else 2.0 * (attempt + 1)


def fetch_json(url: str, timeout: float = 20.0, sleep: Callable[[float], None] = time.sleep):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    for attempt in range(MAX_RETRIES + 1):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            if error.code not in RETRY_STATUSES or attempt == MAX_RETRIES:
                raise
            sleep(min(retry_wait(error, attempt), 30.0))
    raise AssertionError("unreachable")


# Network, decoding and unexpected-shape errors: report the board or job and move on.
FETCH_ERRORS = (urllib.error.URLError, OSError, ValueError)
SHAPE_ERRORS = (AttributeError, TypeError, KeyError)


def run(boards, include, exclude, location, skip, details, delay, fetch=fetch_json, log=sys.stderr):
    results: list[Job] = []
    seen_urls: set[str] = set()
    for index, (provider, slug) in enumerate(boards):
        if index:
            time.sleep(delay)
        try:
            data = fetch_board(provider, slug, fetch, delay)
            jobs = PARSERS[provider](slug, data)
        except FETCH_ERRORS + SHAPE_ERRORS as error:
            print(f"skipped {provider}:{slug} ({type(error).__name__}: {error})", file=log)
            continue
        if not jobs:
            print(f"no postings at {provider}:{slug}", file=log)
        kept = []
        for job in filter_jobs(jobs, include, exclude, location, skip):
            key = normalize_url(job.url)
            if key in seen_urls:  # the same board listed twice, or two slugs for one company
                continue
            seen_urls.add(key)
            kept.append(job)
        if details:
            raw_by_id = {str(j.get("id")): j for j in data.get("jobs", [])} if provider == "ashby" else {}
            for job in kept:
                try:
                    if provider == "ashby":
                        text = detail_text(provider, raw_by_id.get(job.job_id, {}))
                    else:
                        time.sleep(delay)
                        text = detail_text(provider, fetch(detail_url(provider, slug, job)))
                except FETCH_ERRORS + SHAPE_ERRORS as error:
                    print(f"no details for {job.url} ({type(error).__name__}: {error})", file=log)
                    continue
                job.years = extract_years(text)
                job.requirements = requirements_excerpt(text)
        results += kept
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--boards", required=True, help="file with one provider:slug per line")
    parser.add_argument("--location", default="", help="regex the job location must match, e.g. 'Bengaluru|Bangalore'")
    parser.add_argument("--include", default=DEFAULT_INCLUDE, help="regex the title must match")
    parser.add_argument("--exclude", default=DEFAULT_EXCLUDE, help="regex that drops a title ('' to keep all)")
    parser.add_argument("--skip-file", help="file of job URLs or IDs to leave out, one per line (e.g. the tracker's link column)")
    parser.add_argument("--details", action="store_true", help="also fetch each match's description for years and requirements")
    parser.add_argument("--delay", type=float, default=0.3, help="seconds between requests (default 0.3)")
    parser.add_argument("--json", action="store_true", help="print JSON instead of tab-separated lines")
    args = parser.parse_args(argv)

    try:
        boards = read_boards(Path(args.boards))
        skip = (set(), set())
        if args.skip_file:
            skip = build_skip(Path(args.skip_file).read_text(encoding="utf-8").splitlines())
        for pattern in (args.include, args.exclude, args.location):
            re.compile(pattern)
        if args.delay < 0:
            raise ValueError("--delay cannot be negative")
    except (OSError, ValueError, re.error) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2

    jobs = run(boards, args.include, args.exclude, args.location, skip, args.details, args.delay)
    if args.json:
        print(json.dumps([asdict(j) for j in jobs], indent=2, ensure_ascii=False))
    else:
        for job in jobs:
            cells = [job.provider, job.company, job.title, job.location, job.posted, job.url]
            if args.details:
                cells += [job.years, job.requirements]
            print("\t".join(re.sub(r"[\t\r\n]+", " ", c) for c in cells))
    print(f"{len(jobs)} matching role(s) from {len(boards)} board(s).", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
