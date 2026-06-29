# job-radar — Build Specification

Imperative spec for the coding agent. Build v1 only. Do not implement Section 4.

## 1. Architecture & conventions
- **Language:** Python 3.11+. Standard library plus `requests` (HTTP) and `resend` (email) only. No web framework.
- **Config:** `companies.txt` — one careers-page URL per line, managed manually. Ignore blank lines and lines starting with `#`.
- **State:** `seen.json` — IDs of previously processed jobs.
- **Automation:** GitHub Actions workflow at `.github/workflows/job-radar.yml`, daily cron.
- **Notifications:** HTML email digest via the Resend API.
- **Build incrementally, in this order:** (1) resolver + fetch + normalize, runnable locally printing results; (2) diff + first-run seeding; (3) keyword filter; (4) email dispatch behind a dry-run flag; (5) the GitHub Action last. Each stage should run on its own before the next is added.

## 2. Pipeline

### Stage 1 — Resolve & fetch
Read URLs from `companies.txt`. **Do NOT scrape HTML.** Detect the ATS from the domain, take the last path segment as `{slug}`, and construct the public ATS JSON API endpoint:

| Domain | API endpoint |
|---|---|
| `ashbyhq.com` | `https://api.ashbyhq.com/posting-api/job-board/{slug}?includeCompensation=true` |
| `greenhouse.io` | `https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true` |
| `lever.co` | `https://api.lever.co/v0/postings/{slug}?mode=json` |
| `smartrecruiters.com` | `https://api.smartrecruiters.com/v1/companies/{slug}/postings` |
| `workable.com` | `https://apply.workable.com/api/v1/widget/accounts/{slug}?details=true` |

Unrecognized domains (Workday, custom sites): skip with a logged warning. Out of scope for v1.

Wrap each company's request in `try/except` so one failing endpoint does not crash the run; log the failure and continue. Track which companies fetched successfully (needed by Stage 5).

**Normalize** every ATS response into:
`{"id": str, "title": str, "location": str, "url": str, "description": str}`

For `id`, use each ATS's **native stable unique job identifier**; if none is exposed, fall back to the canonical job URL. Never key on array position or on mutable fields.

### Stage 2 — Diff & first-run seeding
Load `seen.json` (a list/set of IDs). New roles = fetched IDs not present in `seen.json`.
**First-run constraint:** if `seen.json` is missing or empty, populate it with all currently open IDs and **silently skip notification**. This prevents inbox spam on first deployment.

### Stage 3 — Keyword filter (v1)
Filter new roles by **job title** (not description — matching description on terms like "Python" passes nearly every tech job).
Use **case-insensitive, word-boundary** matching (regex `\b…\b`) so `"ML"` does not match "HTML" and `"data"` does not match "database".
Keep a role if its title matches any target term:
`software engineer, developer, engineer, backend, frontend, full stack, devops, sre, platform, ml, machine learning, data, python, react, java`
(Edit this list freely; it lives in code as a constant.)

### Stage 4 — Notify
Only if matching new roles exist. Send one HTML digest (company, title, location, link per role) via the `resend` Python SDK.
- Sender: `onboarding@resend.dev` (free sandbox; no domain verification).
- **Sandbox limitation:** with that sender, Resend delivers **only to the Resend account owner's email**. Set `TARGET_EMAIL` to that address for v1; routing elsewhere requires verifying a domain (v2).
- Recipient: env var `TARGET_EMAIL`. API key: env var `RESEND_API_KEY`.
- **Dry-run:** if env var `DRY_RUN` is set (or a `--dry-run` flag is passed), print the digest to stdout instead of sending. Use this to test Stages 1–3 locally without Resend.

### Stage 5 — Persist
Add the new IDs (from successfully fetched companies only) to state and overwrite `seen.json`.
**Guard:** if **all** company fetches failed (zero jobs fetched), treat the run as failed and **do not overwrite** `seen.json` — otherwise a bad-network run wipes state and the next run re-notifies everything.

## 3. GitHub Actions
`job-radar.yml` must include:
- A `schedule` cron trigger. Express my preferred local time, converted to **UTC** (cron is UTC). Also add `workflow_dispatch` for manual runs.
- `permissions: { contents: write }` so the default `GITHUB_TOKEN` can commit and push the updated `seen.json`.
- `RESEND_API_KEY` and `TARGET_EMAIL` injected from repository secrets.
- **Commit guard:** only commit/push when `seen.json` actually changed, e.g. `git diff --quiet -- seen.json || (git add seen.json && git commit -m "update seen jobs" && git push)`. A no-change day must not fail the run.

## 4. Future scope (v2 — DO NOT IMPLEMENT IN V1)
Replace the Stage 3 keyword filter with an LLM fit-scoring module: send each new role plus my résumé (read from a **`.gitignore`d** `resume.txt`) to an LLM and get structured JSON back (fit score 1–10 + one-line reasoning); notify only on good fits. One call per role — not an autonomous agent; adds one provider API key as a repo secret.
**Provider undecided — keep both viable, decide later:** Anthropic Claude (Messages API) or Google Gemini (`google-genai` SDK with `response_schema`). Use Pydantic for the output schema either way.

## 5. Etiquette
Run at most once or twice a day; do not hammer the ATS endpoints. Skip any site whose terms forbid automated access.