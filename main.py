"""Job-radar pipeline entry point."""

import argparse
import json
import logging
import os
import re
import sys

from fetch import fetch_all
from notify import send_digest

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


def run(dry_run: bool = False) -> None:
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

    send_digest(matched_jobs, dry_run=dry_run)

    if not dry_run:
        save_seen(seen | fetched_ids)
        log.info("seen.json updated (%d total IDs).", len(seen | fetched_ids))
    elif not matched_jobs:
        log.info("No matching new jobs. Nothing to do.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="Print digest instead of sending email")
    args = parser.parse_args()
    dry_run = args.dry_run or bool(os.environ.get("DRY_RUN"))
    run(dry_run=dry_run)
