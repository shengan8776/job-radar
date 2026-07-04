"""Stage 1: resolve ATS, fetch jobs, normalize to a common schema."""

import logging
from urllib.parse import urlparse

import requests

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger(__name__)

ATS_APIS = {
    "ashbyhq.com": "https://api.ashbyhq.com/posting-api/job-board/{slug}?includeCompensation=true",
    "greenhouse.io": "https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true",
    "lever.co": "https://api.lever.co/v0/postings/{slug}?mode=json",
    "smartrecruiters.com": "https://api.smartrecruiters.com/v1/companies/{slug}/postings",
    "workable.com": "https://apply.workable.com/api/v1/widget/accounts/{slug}?details=true",
}


def detect_ats(url: str) -> tuple[str, str] | None:
    """Return (ats_domain, slug) or None if domain is unrecognized."""
    host = urlparse(url).hostname or ""
    slug = urlparse(url).path.rstrip("/").rsplit("/", 1)[-1]
    for domain in ATS_APIS:
        if domain in host:
            return domain, slug
    return None


def build_api_url(ats: str, slug: str) -> str:
    return ATS_APIS[ats].format(slug=slug)


def normalize_ashby(data: dict) -> list[dict]:
    jobs = []
    for job in data.get("jobs", []):
        jobs.append({
            "id": str(job["id"]),
            "title": job.get("title", ""),
            "location": job.get("location", ""),
            "url": job.get("jobUrl", ""),
            "description": job.get("descriptionHtml", ""),
        })
    return jobs


def normalize_greenhouse(data: dict) -> list[dict]:
    jobs = []
    for job in data.get("jobs", []):
        location = ""
        offices = job.get("offices", [])
        if offices:
            location = offices[0].get("name", "")
        jobs.append({
            "id": str(job["id"]),
            "title": job.get("title", ""),
            "location": location,
            "url": job.get("absolute_url", ""),
            "description": job.get("content", ""),
        })
    return jobs


def normalize_lever(data: list) -> list[dict]:
    jobs = []
    for job in data:
        location = job.get("categories", {}).get("location", "")
        jobs.append({
            "id": job["id"],
            "title": job.get("text", ""),
            "location": location,
            "url": job.get("hostedUrl", ""),
            "description": job.get("descriptionPlain", ""),
        })
    return jobs


def normalize_smartrecruiters(data: dict) -> list[dict]:
    jobs = []
    for job in data.get("content", []):
        location = ""
        loc = job.get("location", {})
        if loc:
            parts = [loc.get("city", ""), loc.get("country", "")]
            location = ", ".join(p for p in parts if p)
        jobs.append({
            "id": str(job["id"]),
            "title": job.get("name", ""),
            "location": location,
            "url": job.get("ref", ""),
            "description": "",
        })
    return jobs


def normalize_workable(data: dict) -> list[dict]:
    jobs = []
    for job in data.get("jobs", []):
        jobs.append({
            "id": job.get("shortcode") or job.get("url", ""),
            "title": job.get("title", ""),
            "location": job.get("location", {}).get("city", "") if isinstance(job.get("location"), dict) else "",
            "url": job.get("url", ""),
            "description": job.get("description", ""),
        })
    return jobs


NORMALIZERS = {
    "ashbyhq.com": normalize_ashby,
    "greenhouse.io": normalize_greenhouse,
    "lever.co": normalize_lever,
    "smartrecruiters.com": normalize_smartrecruiters,
    "workable.com": normalize_workable,
}


def fetch_company(careers_url: str) -> tuple[list[dict], bool]:
    """Fetch and normalize jobs for one company URL. Returns (jobs, success)."""
    result = detect_ats(careers_url)
    if result is None:
        log.warning("Unrecognized ATS, skipping: %s", careers_url)
        return [], False

    ats, slug = result
    api_url = build_api_url(ats, slug)
    log.info("Fetching %s (%s slug=%s)", careers_url, ats, slug)

    try:
        resp = requests.get(api_url, timeout=15, headers={"User-Agent": "job-radar/1.0"})
        resp.raise_for_status()
        data = resp.json()
    except Exception as exc:
        log.error("Failed to fetch %s: %s", careers_url, exc)
        return [], False

    jobs = NORMALIZERS[ats](data)
    log.info("  → %d jobs", len(jobs))
    return jobs, True


def load_companies(path: str = "companies.txt") -> list[str]:
    try:
        with open(path) as f:
            lines = f.readlines()
    except FileNotFoundError:
        log.error("companies.txt not found")
        return []
    return [l.strip() for l in lines if l.strip() and not l.startswith("#")]


def fetch_all(companies_path: str = "companies.txt") -> tuple[list[dict], int]:
    """Fetch all companies. Returns (all_jobs, successful_fetch_count)."""
    urls = load_companies(companies_path)
    all_jobs: list[dict] = []
    success_count = 0

    for url in urls:
        jobs, ok = fetch_company(url)
        if ok:
            all_jobs.extend(jobs)
            success_count += 1

    return all_jobs, success_count


if __name__ == "__main__":
    jobs, successes = fetch_all()
    print(f"\nFetched {len(jobs)} jobs from {successes} companies.\n")
    for job in jobs:
        print(f"[{job['id']}] {job['title']} — {job['location']}")
        print(f"  {job['url']}")
