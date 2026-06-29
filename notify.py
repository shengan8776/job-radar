"""Stage 4: build and send (or dry-run print) the HTML email digest."""

import logging
import os

log = logging.getLogger(__name__)

SENDER = "onboarding@resend.dev"


def _build_html(jobs: list[dict]) -> str:
    rows = "\n".join(
        f"""    <tr>
      <td style="padding:8px 12px;border-bottom:1px solid #eee">
        <a href="{job['url']}" style="font-weight:bold;color:#1a1a1a;text-decoration:none">{job['title']}</a><br>
        <span style="color:#666;font-size:0.9em">{job['location']}</span>
      </td>
    </tr>"""
        for job in jobs
    )
    return f"""<!DOCTYPE html>
<html>
<body style="font-family:sans-serif;max-width:600px;margin:0 auto;padding:24px">
  <h2 style="color:#1a1a1a">Job Radar — {len(jobs)} new match{'es' if len(jobs) != 1 else ''}</h2>
  <table style="width:100%;border-collapse:collapse">
{rows}
  </table>
  <p style="color:#999;font-size:0.8em;margin-top:24px">Sent by job-radar</p>
</body>
</html>"""


def _build_text(jobs: list[dict]) -> str:
    lines = [f"Job Radar — {len(jobs)} new match{'es' if len(jobs) != 1 else ''}\n"]
    for job in jobs:
        lines.append(f"{job['title']} — {job['location']}")
        lines.append(f"  {job['url']}")
    return "\n".join(lines)


def send_digest(jobs: list[dict], dry_run: bool = False) -> None:
    if not jobs:
        return

    html = _build_html(jobs)
    text = _build_text(jobs)

    if dry_run:
        print("=== DRY RUN — digest that would be sent ===")
        print(text)
        print("===========================================")
        return

    target = os.environ.get("TARGET_EMAIL")
    api_key = os.environ.get("RESEND_API_KEY")

    if not target:
        log.error("TARGET_EMAIL not set — cannot send email.")
        return
    if not api_key:
        log.error("RESEND_API_KEY not set — cannot send email.")
        return

    import resend
    resend.api_key = api_key

    resp = resend.Emails.send({
        "from": SENDER,
        "to": [target],
        "subject": f"Job Radar — {len(jobs)} new match{'es' if len(jobs) != 1 else ''}",
        "html": html,
        "text": text,
    })
    log.info("Email sent. id=%s", resp.get("id"))
