"""Job-radar pipeline entry point."""

import json
import logging
import re
import sys

from fetch import fetch_all

KEYWORDS = [
    "software engineer", "developer", "engineer", "backend", "frontend",
    "full stack", "devops", "sre", "platform", "ml", "machine learning",
    "data", "python", "react", "java",
]
_KEYWORD_RE = re.compile(
    "|".join(r"\b" + re.escape(kw) + r"\b" for kw in KEYWORDS),
    re.IGNORECASE,
)


def keyword_match(job: dict) -> bool:
    return bool(_KEYWORD_RE.search(job["title"]))

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger(__name__)

SEEN_PATH = "seen.json"


def load_seen() -> set[str]:
    try:
        with open(SEEN_PATH) as f:
            data = json.load(f)
        return set(data) if data else set()
    except FileNotFoundError:
        return set()


def save_seen(ids: set[str]) -> None:
    with open(SEEN_PATH, "w") as f:
        json.dump(sorted(ids), f, indent=2)


def run() -> None:
    jobs, success_count = fetch_all()

    if success_count == 0:
        log.error("All fetches failed — aborting to preserve seen.json.")
        sys.exit(1)

    fetched_ids = {job["id"] for job in jobs}
    seen = load_seen()
    first_run = len(seen) == 0

    if first_run:
        log.info("First run: seeding seen.json with %d IDs, skipping notification.", len(fetched_ids))
        save_seen(fetched_ids)
        return

    new_jobs = [job for job in jobs if job["id"] not in seen]
    matched_jobs = [job for job in new_jobs if keyword_match(job)]
    log.info("%d new job(s) found, %d match keyword filter.", len(new_jobs), len(matched_jobs))

    for job in matched_jobs:
        print(f"[NEW] {job['title']} — {job['location']}")
        print(f"      {job['url']}")

    # Stage 5 will persist here; for now just report
    if not matched_jobs:
        log.info("No matching new jobs. Nothing to do.")


if __name__ == "__main__":
    run()
