# Version History

## Unreleased

### Security

## 0.84.1
- Fix the admin Email Statistics page showing "Unable to fetch SES quota" and "Grant ce:GetCostAndUsage permission". The SES IAM user could only send email; Terraform now gives it a separate read-only policy for the SES quota, send statistics and SES costs (Cost Explorer bills $0.01 per request, about 2¢ per page view)

## 0.84.0
- "Upcoming" and this year's "Past" now have their own arrows (V open, ^ closed). Both start open and can be closed independently, so you can hide either one
- Print PDF leaves out closed sections, e.g. close this year's Past to print without it
- Opening an older year still closes everything else; from there, clicking Upcoming or this year's Past reopens just that section

## 0.83.0
- Past events are grouped by year. This year's past events are listed under "Past 2026" as before; each older year is a single closed line with an up chevron (^). Opening a year shows only that year, with a down chevron (V) to close it, while Upcoming and this year's past collapse to one-line headings that return to the normal view. Applies to the schedule page and the public schedule page
- Print PDF matches the screen: this year's past events normally, or only the opened older year
- "Notify Crew via Email" now appears only under Upcoming and uses the events ticked there

## 0.82.0
- Crew RSVP modal redesigned: Yes / Maybe and No / Remove sit two per row, with Cancel and Save below. Picking a status only selects it; Save stays disabled until the choice changes and shows a spinner while saving. "View Profile" is now a small link under the name, and "Clear" is called "Remove"
- Saving a crew RSVP no longer reloads the page: the badge updates in place and a short confirmation (e.g. "Andy Myrick → Yes") appears. Scroll position and ticked events are kept. If the session expired or JavaScript is off it falls back to the old full-page save
- RSVP emails (to crew when the skipper changes their RSVP, and to the skipper when crew RSVP) are sent in the background after the response, so saving never waits on SES. `BACKGROUND_TASKS=false` sends them inline

### Security
- 2026-12-17: rebuilt image `:0.81.11-20261217` to fix CVE-2026-150246 (login.defs, passwd)

## 0.81.12
- Fix "Notify Crew via Email" showing "No events selected." when you tick an upcoming event and press the Notify button at the bottom of the page, under Past. Each button only counted ticks in its own table; both now use every ticked event

## 0.81.11
- Fix intermittent Lightsail deploy failures ("Health checks failed", then "Took too long", seen in v0.81.6, v0.81.7 and v0.81.10). The container spent about 40 seconds on two separate `flask` commands before gunicorn listened, and Lightsail gave up after two failed health checks
  - New `flask prepare` runs migrations and the admin check in one process; `entrypoint.sh` uses it. `flask init-admin` still exists
  - The deploy health check now allows 6 failures (3 minutes) instead of 2
- The non-root `USER` revert in v0.81.8 was based on a wrong diagnosis: v0.81.10 ran as root and failed the same way. Non-root can be retried once deploys are reliable

## 0.81.10
- Security: the Terraform workflow runs with least privilege. `GITHUB_TOKEN` is read-only, PRs from forks never run Terraform (it can execute code during `plan`), and the AWS keys and DB password reach only the init/plan/apply steps rather than the whole job or the setup action. Checkout no longer keeps the token on disk, and `-input=false` and a 5-minute lock wait are set
- PR plans and master plan/apply runs now queue separately, so a PR run can't cancel a pending master apply

## 0.81.9
- Security: Terraform state, which holds the database password and bucket keys, is now locked during runs (`use_lockfile`, an S3 lock file) so two applies can't corrupt it, and the backend sets `encrypt = true`. The state bucket now also refuses plain-HTTP access (bucket policy, applied directly). It was already private, versioned and encrypted. Terraform 1.10+ is required; CI pins 1.17.3. Run `terraform init -reconfigure` once locally

## 0.81.8
- Run the Docker image as root again. With the non-root `app` user (v0.81.6), Lightsail deployments failed the health check with "Took too long" (v0.81.6 and v0.81.7, no app errors), so production stayed on v0.81.5. The `app` user, read-only code and `.dockerignore` changes are kept; only the `USER` switch is off until the Lightsail problem is understood. This deploy also ships v0.81.6's other changes and v0.81.7's safer deploy secrets

## 0.81.7
- Security: the Lightsail deploy no longer pastes secrets into the script. They arrive as step environment variables and `jq` builds the container JSON, so a quote, backslash or `$` in a secret can't run a command or break the config. The JSON file is owner-only and deleted after the step
- Security: the deploy no longer prints the `create-container-service-deployment` response, which echoed every container environment variable into the Actions log. The URL-encoded MySQL password is masked too
- The MySQL user and password are now URL-encoded in `DATABASE_URL`, so characters like `@` or `:` work. Store the `MYSQL_PASSWORD` secret raw, not pre-encoded

## 0.81.6
- Security: the Docker image now runs as an unprivileged `app` user (uid 10001) instead of root. The app code is root-owned and read-only to it, and only `/app/uploads` is writable. An old local `uploads` volume needs a one-time `chown`; the command is in the README
- Local `uploads/`, `.dev.log`, `.flask.pid` and `.pytest_cache` are no longer copied into locally built images
- Fix the nightly scan's in-image test run: tests that need `scripts/` or the `Dockerfile` skip themselves when those files aren't in the image

## 0.81.5
- Security: the app no longer falls back to a hard-coded `SECRET_KEY`. It refuses to start when the key is empty or a known placeholder, since a known key lets anyone forge a login cookie. Tests and debug mode get a random key instead
- Security: session and remember-me cookies are now `Secure` (HTTPS-only), `HttpOnly` and `SameSite=Lax`. Local Docker and `./dev.sh` set `SESSION_COOKIE_SECURE=false` because they run over plain http

## 0.81.4
- Security: the SES bounce/complaint webhook (`/webhooks/ses`) now verifies the AWS SNS signature and only accepts the topic in the new required `SES_SNS_TOPIC_ARN` setting; subscription confirmations are only followed to SNS hosts. Previously anyone could POST fake bounces and opt users out of email
- Security: regatta document downloads now check the viewer can see the regatta, so documents of other people's private regattas can no longer be fetched by ID
- Security: document and location links must be `http(s)` — `javascript:` and other schemes are rejected on save and import and never rendered as links (pages, admin import screens, iCal feed), and external links open with `rel="noopener noreferrer"`
- Security: admin URL imports re-check every redirect hop against the private-network guard, so a public URL can no longer redirect the server to an internal address
- README: how to find the SNS topic ARN and how the SES → SNS → webhook wiring is set up

## 0.81.3
- Security: the login page's `?next=` parameter now only redirects to a path on this site. Absolute URLs (`https://…`), scheme-relative `//host`, backslash forms and control characters are ignored and the user lands on `/`, closing an open redirect a phishing link could use right after a real login
- Fix login not returning you to the page you were trying to open: the login form dropped `?next=`, so after a logged-out visit to e.g. `/profile` you always landed on `/`. The form now keeps it

## 0.81.2
- Add Claude Code subagents (Sonnet, low effort): `test-runner` (`.claude/agents/test-runner.md`) runs `pytest` and reports results, and `/browser-test` now forks into it automatically; `code-reviewer` (`.claude/agents/code-reviewer.md`, read-only) reviews the branch diff for bugs, security issues and missing tests/migrations/version bumps. `/release` runs both and fixes `important` review findings before shipping. AGENTS.md and README updated

## 0.81.1
- `/release` now runs the whole release end to end without asking at each step: creates the branch if still on `master`, runs `pytest`, runs `/browser-test` only when app code, templates, routes or static files changed, then commit → push → PR → merge → tag → cleanup → `/verify-deploy`. It stops and reports on any failure. AGENTS.md updated to match (tests no longer need a prompt; no commits outside a release)

## 0.81.0
- Add weekly Claude model check (`.github/workflows/claude-model-check.yml`, Mondays 07:00 UTC): `scripts/check_claude_model.py` reads `CLAUDE_MODEL` from `app/admin/ai_service.py`, confirms it's still served via the Models API and still "Active" on Anthropic's model-deprecations page, and opens an `ai/model-check` issue if it's gone, deprecated or retired (closes it once the model is healthy again)

## 0.80.1
- Local Docker: `docker-compose.yml` now builds `DATABASE_URL` from `MYSQL_USER` / `MYSQL_PASSWORD` / `MYSQL_DATABASE`, so the password is set once in `.env` and the app can't drift from the one MySQL was initialised with (the cause of "Access denied for user 'racecrew'"). `DATABASE_URL` is removed from `.env.example`; production is unchanged

## 0.80.0
- Add Claude Code skills: `/release` (version bump, `VERSIONS.md`, checks, then commit → PR → merge → tag → cleanup → `/verify-deploy`, confirming each step), `/new-migration` (hand-written Alembic migration with the next sequential revision ID, verified upgrade → downgrade → upgrade on local Docker MySQL) and `/security-fix` (resolve a `security/vulnerability-scan` issue or Dependabot alert on a `deps/` branch, verified with `pytest` and a local Trivy scan)
- `/verify-deploy` now waits for the deploy run with a loop that tolerates GitHub API errors (`gh run watch` exited 1 on a transient 502)
- AGENTS.md (CLAUDE.md): procedures moved into the skills and replaced by short rules with pointers to them; dropped the out-of-date test file list and corrected the Docker section (local stack is `web` + `db`)

## 0.79.2
- Fix navbar overflowing on tablets (768–1090px wide, e.g. iPad portrait and landscape): the expanded menu with the logo and admin items needed ~940–1060px, cutting off the Admin menu and avatar. The navbar now stays collapsed (hamburger menu) below 1200px

## 0.79.1
- `/browser-test` now builds and tests the local Docker container (verifies `/version` matches the code), creates/deletes its own test crew on an empty DB, uses borderless iframes and a 768–1200px breakpoint sweep for responsive checks, and documents the `.env` `DATABASE_URL`/`MYSQL_PASSWORD` mismatch workaround
- CLAUDE.md: `/browser-test` against Docker is required alongside `pytest` before offering to commit/PR when app code, templates, routes or static files change

## 0.79.0
- Add public `GET /version` endpoint returning `{"version": "X.Y.Z"}` (`Cache-Control: no-store`)
- Deploy verification now polls `/version` and fails the deploy if the live version doesn't match the release (push deploys and nightly security rebuilds)
- Add `/verify-deploy` Claude Code skill: after merge + tag, watches the deploy run and confirms the live `/version` and page footer show the new version

## 0.78.0
- Add `/browser-test` Claude Code skill (`.claude/skills/browser-test/`): Claude in Chrome smoke-tests the locally running app — core flows, pages changed on the branch, mobile/tablet/desktop widths, console errors — and reports pass/fail. Documented in README and CLAUDE.md

### Security
- 2026-11-26: rebuilt image `:0.77.3-20261126` to fix CVE-2026-124851 (libzstd1)
- 2026-11-21: rebuilt image `:0.77.3-20261121` to fix CVE-2026-28684 (python-dotenv); merged Dependabot #184

## 0.77.3
- Fix crew invite sign-up showing "Not Found" after a double-tapped **Create Account**: the first submit registered the user and cleared the invite token, and the second hit the used token. The button now disables on submit, and a used or invalid invite link redirects to the schedule (if logged in) or to login with a message instead of returning a 404

## 0.77.2
- Set RSVP modal: the Yes / Maybe / No / Clear buttons are now disabled until a crew member is selected (the old "hide until selected" never worked, because Bootstrap's `.d-grid` overrides inline `display:none`)

## 0.77.1
- Fix AI schedule import and document discovery failing with a 404: `claude-sonnet-4-20250514` was retired; switch to `claude-sonnet-5-5` at `low` effort
- Read the response text from `text` blocks only (skipping thinking blocks), and show a clear error when the model declines or returns nothing
- Raise `max_tokens` (thinking now counts toward it) and the request timeout to 60s; update AI cost tracking to Sonnet 5.5 pricing ($2/$10 per MTok)

## 0.77.0
- Nightly security loop now fixes Dependabot alerts on its own: open Dependabot security PRs that touch only `requirements.txt` are merged into the rebuild, rescanned (the rebuilt image must have each alert's patched version), tested, deployed, and then merged to `master`
- Dependabot alerts of MEDIUM severity and above are now included (Trivy stays at HIGH/CRITICAL)
- Add `.github/dependabot.yml`: pip security updates only, grouped into one PR; routine version updates stay off

### Security
- 2026-11-08: rebuilt image `:0.76.0-20261108` to fix CVE-2026-76844, CVE-2026-85091 (zlib1g)
- 2026-11-05: rebuilt image `:0.76.0-20261105` to fix CVE-2026-109518 (apt, libapt-pkg7.0)
- 2026-10-28: rebuilt image `:0.76.0-20261028`

## 0.76.0
- Replace the weekly rebuild and Dependabot version-update PRs with a nightly security loop (`vulnerability-scan.yml`): scan `:latest` with Trivy plus open Dependabot alerts; on findings, rebuild as `:<version>-<YYYYMMDD>`, rescan, and run the test suite inside the rebuilt image; deploy and verify if clean, otherwise open/update a GitHub issue
- Successful nightly rebuilds move `:latest` and record themselves under `## Unreleased` in `VERSIONS.md` via an automatically merged bot PR
- Extract Lightsail deployment into a reusable `lightsail-deploy.yml` that also verifies the deployment is `ACTIVE`, running the expected image, and responding
- Stop pushing date tags on push builds; `VERSIONS.md`-only commits no longer trigger a deploy
- GHCR cleanup never deletes release (`X.Y.Z`) tags
- Remove `.github/dependabot.yml` (routine version updates); Dependabot alerts and security updates stay on

## 0.75.0
- Stop security maintenance from producing a release per CVE: security/dependency-only changes now go on `deps/` branches with no version bump and a one-line entry under `## Unreleased` → `### Security`, which rolls into the next `feature/`/`fix/` release (policy in `AGENTS.md`)
- Add a weekly scheduled rebuild + redeploy (Monday 04:00 UTC, before the 06:00 daily Trivy scan) to `deploy.yml` so Debian package CVEs are patched without a code change
- Make the `:<version>` image tag immutable — it is pushed only on the first build of a version; every build also gets a `:<version>-<YYYYMMDD>` tag, so rolling back to `:<version>` always yields the original release
- Add `.github/dependabot.yml` with grouped weekly updates for pip, the Docker base image, and GitHub Actions
- Collapse the 0.74.2–0.74.17 security-maintenance entries into one summary

## 0.74.2 – 0.74.17
- Security: dependency CVE bumps (cryptography, urllib3, certifi, weasyprint, msgpack, setuptools, brotli, pypdf), Debian package rebuilds, pip removed from runtime image
- CI: GitHub Actions moved to Node.js 24; runners pinned to `ubuntu-24.04`

## 0.74.1
- Add a "Database" section to `AGENTS.md` requiring that every feature or code change depending on a schema update must have a corresponding migration applied first — codifies a rule that had been implicit and prevents PRs from landing code that references not-yet-migrated columns

## 0.74.0
- Adopt the cross-tool [AGENTS.md](https://agents.md) convention: `AGENTS.md` is now the canonical source of project standards for AI coding agents (Cursor, Codex, Aider, etc.), and `CLAUDE.md` is a symlink to it so Claude Code continues to load the same instructions without duplicating content

## 0.73.7
- Bump `cryptography` pin from `46.0.5` to `48.0.1` to patch GHSA-537c-gmf6-5ccf (HIGH; vulnerable OpenSSL bundled in `cryptography` wheels), flagged by the daily Trivy scan (closes #151)

## 0.73.6
- Rebuild image to pick up Debian `openssl`/`libssl3t64`/`openssl-provider-legacy` `3.5.6-1~deb13u2`, which patches CVE-2026-45447 (HIGH; malformed PKCS#7/S/MIME signed messages) flagged by the daily Trivy scan against the stale `:latest` built on 2026-05-17; no Dockerfile changes needed because `apt-get upgrade` already runs on every build and the deploy workflow does not cache layers (closes #149)

## 0.73.5
- Pin `urllib3>=2.7.0` in `requirements.txt` to patch CVE-2026-44431 (HIGH; sensitive headers forwarded across origins in proxied low-level redirects) and CVE-2026-44432 (HIGH; decompression-bomb safeguards bypassed in streaming API), both flagged against the transitively-installed `urllib3 2.6.3` by the daily Trivy scan (closes #147)

## 0.73.4
- Purge `linux-libc-dev` (Debian kernel headers) from the runtime image after `pip install`, eliminating 99 HIGH kernel CVEs flagged by the daily Trivy scan; the package is pulled in transitively by `gcc` for builds, has no runtime use in the container (containers share the host kernel), and `apt-get autoremove` cleans up other build-only deps no longer needed

## 0.73.3
- Bring the 18-day training curriculum (training/) up to date with the current application: 7 blueprints (added `help`), 10 models + `skipper_crew`, new permission helper `can_set_crew_rsvp`, public per-skipper schedule pages, skipper-sets-crew-RSVP flow, queued/rate-limited email sender + `process-email-queue` CLI, `crew_rsvp_changed` notification, AI usage logging with monthly budget cap, optional Yacht Club / About Me profile fields, password reset flow, and updated SiteSetting / email template / CLI references in the appendix

## 0.73.2
- Simplify GHCR retention workflow to a single step (`keep-n-tagged: 5` + `delete-untagged: true`); the previous three-step regex-filtered version deleted 0 release versions because each commit's package version carries both semver and SHA tags simultaneously, which made each step's tag filter skip every version

## 0.73.1
- Wrap transactional emails in a light-gray (`#F8F9FA`) page with a white (`#FFFFFF`) inner card so messages have a more polished, modern look across email clients
- Move the logo above the white card so it sits on the light-gray page background
- Place the logo on a dark slate (`#1f2937`) rounded panel so the transparent PNG's white elements remain visible

## 0.73.0
- Add weekly GHCR retention workflow (`ghcr-cleanup.yml`) that keeps `:latest`, the 5 most recent semver release tags, and SHA-only tags newer than 30 days; deletes everything else and any untagged manifests
- Sort the "Set RSVP" crew picker alphabetically by display name (case-insensitive)
- Sort the "My Crew" page alphabetically by display name (case-insensitive); skipper stays pinned at the top

## 0.72.4
- Deploy workflow polls for any in-progress Lightsail deployment before calling `create-container-service-deployment`, preventing back-to-back deploys from failing with `InvalidInputException: deployment N is in progress`

## 0.72.3
- Drop GHA Docker build cache from the deploy workflow so every push rebuilds from scratch and `apt-get upgrade` always pulls patched Debian system packages
- Revert the `APT_REFRESH` Dockerfile arg added in 0.72.2 (no longer needed without the build cache)

## 0.72.2
- Patch `libtiff6` CVE-2026-4775 (HIGH) by adding an `APT_REFRESH` build arg to bust the GHA Docker cache for the apt layer, so `apt-get upgrade` picks up patched system packages on the next build (closes #134)

## 0.72.1
- Daily vulnerability scan workflow now assigns the new issue to the repo owner and @mentions them on each comment, so GitHub sends an email each time the scan finds CRITICAL/HIGH vulnerabilities

## 0.72.0
- Skipper can set crew RSVP status (Yes/No/Maybe/Clear) on behalf of crew members via clickable crew badges, with View Profile link in the modal
- "+" badge in its own column allows setting RSVP for crew (including pending) who haven't responded
- Skipper's own badge in the crew column is not editable — use the "Your RSVP" dropdown instead
- Crew members receive email notification when their skipper changes their RSVP (skippers do not self-notify)
- Enhanced crew invite: collect name, initials (required), and phone (optional) at invite time
- Resend invitation button on My Crew page for pending members (rate limited to once per day)

## 0.71.0
- Add public schedule page per skipper with anonymous access (`/schedule/<slug>`)
- Published by default; URL slug auto-generated from display name
- Public page shows event details and crew initials with RSVP status (no profile links or private info)
- Public PDF download available at `/schedule/<slug>/schedule.pdf`
- "Public View" button on main schedule page links to the skipper's public URL
- Skipper can toggle publishing on/off in Profile Settings

## 0.70.2
- Fix crew nav link for skipper+crew users: show "My Crew" on own schedule, swap to "<Skipper>'s Crew" when viewing another skipper's schedule

## 0.70.1
- Add optional Yacht Club and About Me fields to user profiles
- Display new fields on view profile page (hidden when empty)
- Editable from Profile Settings and admin Edit User pages

## 0.70.0
- Add crew view for crew members: contextual nav tab shows "<Skipper>'s Crew" with read-only crew list
- Make crew member names clickable profile links in both skipper and crew views
- Nav link is contextual to the schedule being viewed (single skipper always shows; multi-skipper shows when viewing a specific schedule)

## 0.69.4
- Preserve scroll position on RSVP status change so the page doesn't jump to the top after submitting
- Skip sending RSVP notification email when a skipper changes their own RSVP status
- Improve AI extraction prompt to reliably extract city/state from schedule imports (file and paste)
- Add Excel (.xlsx) file import support for schedule imports
- Preserve bulk-select checkbox state across RSVP status changes
- Replace bulk delete confirm dialog with type-to-confirm modal matching schedule delete

## 0.69.3
- Fix Email Statistics 500 error caused by referencing non-existent `BillingViewNotFoundException` exception in botocore

## 0.69.2
- Fix Email Statistics and rate limit queries failing on MySQL due to timezone-aware datetime comparisons against naive DATETIME columns

## 0.69.1
- Remove Calendar Subscription section from Profile Settings page

## 0.69.0
- Add email-based forgot password / reset password flow with 1-hour token expiry
- Upgrade password requirements to 8+ characters with uppercase, lowercase, and number
- Client-side password strength meter on register, profile, and reset pages
- Default Skipper checkbox checked on admin invite form
- Reset emails bypass opt-in and rate limits (critical security email via `_send_via_ses`)
- Generic "if account exists" messaging to prevent email enumeration

## 0.68.0
- Add AI Statistics admin page with usage tracking, cost breakdown, and per-function stats
- Log all Anthropic API calls (tokens, cost) to new `ai_usage_log` table
- Configurable monthly AI budget cap with progress bar (default $20)
- Automatic email alert when AI spending reaches 80% of monthly budget

## 0.67.2
- Fix month divider rows highlighting grey on hover in schedule table
- Update AI extraction prompt to infer city/state from venue name when not explicitly stated (#115)

## 0.67.1
- Fix Email Statistics 500 error when Cost Explorer client creation fails (unbound `client` variable in except handler)
- Fix Cost Explorer query failing on the 1st of the month when Start and End dates are equal

## 0.67.0
- Add public Help & Documentation page with usage guides for all user roles
- Add contact form with honeypot and timestamp spam protection
- Help link visible in navbar for all users, including anonymous visitors

## 0.66.0
- Add Race Crew Network logo header to all HTML emails
- Wrap all email subject lines with sailboat emoji (⛵)
- Branding applied centrally in `_send_via_ses()` so all current and future emails are covered

## 0.65.1
- Auto-delete ImportCache entries older than 30 days to prevent stale data accumulation

## 0.65.0
- Update calendar subscription instructions with accurate per-app guidance for Apple Calendar, Google Calendar, and Outlook (web, Windows, Mac)
- Add "at event start" reminder/notification to all calendar subscription events

## 0.64.1
- Fix RSVP reset: selecting "-" (no response) now deletes the RSVP record instead of showing "Invalid RSVP status" error

## 0.64.0
- Add City, State field to regattas for displaying venue location details (e.g. "Eustis, FL")
- City/State input on create/edit event form and AI import preview
- AI extraction prompt updated to extract city_state as a separate field
- City/State displayed below location on schedule (desktop and mobile), PDF, iCal, and all email templates
- Google Maps auto-generated links include city/state for more accurate results
- Fix calendar subscription URL generating http:// instead of https:// (set PREFERRED_URL_SCHEME default to https)

## 0.63.1
- Fix calendar and email URLs generating http:// instead of https:// behind reverse proxy (add ProxyFix middleware)

## 0.63.0
- Add system-wide email rate limiting (default 50/hour, admin-configurable)
- Emails exceeding rate limit are queued, not dropped — no emails lost
- New EmailQueue model and database migration for persistent queue storage
- Admin alerted when rate limit is hit (alert bypasses rate limit, deduped to 1/hour)
- New Email Statistics admin page with SES quota, Cost Explorer billing, delivery health, and queue status
- Admin can clear pending queue or process it via CLI (`flask process-email-queue`) or API
- Token-authenticated `/admin/api/process-email-queue` endpoint for scheduled queue processing
- Rate Limiting section added to Email Settings page

## 0.62.1
- Fix SSE streaming hangs in AI import (~50% of the time in production)
- Fix client-side buffer bug where TCP chunk splits caused lost SSE events
- Add stream-end detection with "Connection lost" message and Start Over button
- Add 9600-baud typewriter effect and blinking block cursor to terminal modal
- Increase Gunicorn timeout from 30s to 120s for long AI extraction requests
- Wrap server-side SSE generators in try/except to emit error events on failure

## 0.62.0
- Add 18-day training curriculum covering Flask app development through the Race Crew Network codebase
- Four phases: Foundations (Days 1-4), Core Features (Days 5-9), Communication & Integration (Days 10-13), Operations & Advanced (Days 14-18)
- Includes course index, daily lesson plans with code walkthroughs, and quick-reference appendix

## 0.61.0
- Add admin "Assume Identity" feature to impersonate another user for troubleshooting
- Persistent warning banner shown while impersonating with one-click exit
- Full access control: admin-only, cannot impersonate self or pending users

## 0.60.0
- Add "Leave Schedule" button so crew members can remove themselves from a skipper's crew
- Remove admin override for schedule visibility — admins now see only their own and crew schedules like all other users

## 0.59.0
- Rename user-facing "Regatta/Regattas" terminology to "Event/Events" throughout the website
- Update page titles, headings, button labels, flash messages, email templates, and form text
- Rename CSS classes from regatta-* to event-* for consistency
- Internal code identifiers (models, variables, URLs, database) remain unchanged

## 0.58.0
- Combine Import from URL, Import from File, and Paste Schedule Text into a single Import Regattas page
- Remove Import dropdown from navbar; add "Import Regattas" button on home page next to "+ Add Regatta"
- Old import URLs redirect to the new combined page

## 0.57.3
- Force Node.js 24 runtime for transitive action dependencies (e.g. actions/cache inside trivy-action)
- Add `FORCE_JAVASCRIPT_ACTIONS_TO_NODE24: true` env var to deploy and vulnerability-scan workflows

## 0.57.2
- Upgrade all GitHub Actions to Node.js 24 runtime to resolve deprecation warnings
- actions/checkout v4 → v6, docker/login-action v3 → v4, docker/setup-buildx-action v3 → v4
- docker/build-push-action v6 → v7, actions/upload-artifact v4 → v6
- github/codeql-action v3 → v4, aws-actions/configure-aws-credentials v4 → v6
- aquasecurity/trivy-action 0.34.2 → 0.35.0

## 0.57.1
- Fix CVE-2025-47278: Flask session signing fallback key used in wrong order (fixed in 3.1.1)
- Fix CVE-2026-27205: Flask missing `Vary: Cookie` header enabling cache poisoning (fixed in 3.1.3)
- Bump Flask from 3.1.0 to 3.1.3

## 0.57.0
- Add daily vulnerability scan workflow (GitHub Actions) that scans the latest GHCR image with Trivy
- Automatically creates/updates GitHub Issues when CRITICAL/HIGH vulnerabilities are found
- Uploads SARIF results to GitHub Security tab
- Auto-closes issues when scans come back clean

## 0.56.1
- Fix CVE-2026-32274: bump black minimum version to 26.3.1 (arbitrary file writes via cache)
- Fix CVE-2026-0861, CVE-2025-71238: add `apt-get upgrade` to Dockerfile to pick up patched glibc and kernel packages

## 0.56.0
- Add calendar subscribe links to all email footers (notify crew, RSVP reminder, coming-up reminder, crew digest)
- Add calendar subscription banner on home page for users without a subscription
- Add calendar subscription section on profile page with URL copy or generate button

## 0.55.0
- Replace flash+redirect calendar subscribe flow with dedicated subscription page
- Add "Open in Calendar App" button using webcal:// protocol for one-tap subscribe (Apple Calendar, Outlook)
- Add step-by-step setup instructions for Apple Calendar (iPhone/iPad/Mac), Google Calendar, and Outlook
- Subscription URL with copy button for manual setup
- Rename navbar link from "iCal" to "Calendar"
- Add comprehensive tests for subscribe page

## 0.54.1
- Add 30-second timeout to all Anthropic API calls in document discovery and regatta extraction (#77)
- Catch `APITimeoutError` explicitly with clear error message instead of hanging indefinitely
- Existing error handling for connection, rate-limit, and status errors unchanged

## 0.54.0
- Add scheduled email reminders (Phase 2): RSVP daily digest, RSVP reminders (14 days before), and coming-up reminders (3 days before)
- Skippers can switch to daily digest mode for batched RSVP summary emails
- Crew members can choose between immediate and daily digest notification delivery
- RSVP and coming-up reminders only sent to crew previously notified about that regatta
- Crew daily digest batches RSVP reminders and coming-up reminders into one email
- Secured API endpoint (`/admin/api/send-reminders?token=...`) for AWS EventBridge scheduling
- `flask send-reminders` CLI command for local dev/testing
- Admin email settings page adds reminder timing configuration and API token management
- Notification settings section on profile page now available to all users (not just skippers)
- All notification emails include link to switch delivery mode on profile page
- Deduplication via NotificationLog prevents duplicate reminder emails on re-run

## 0.53.0
- Add email notification system (Phase 1)
- Skipper-initiated "Notify Crew" bulk action: select regattas and crew members, send one summary email per crew member
- Automatic RSVP-to-skipper notifications: skipper receives an email when crew RSVPs
- Notification preferences on profile page: skippers can toggle RSVP notifications on/off
- NotificationLog model tracks all sent notifications per regatta-crew pair
- New email templates for crew notifications and RSVP alerts
- Notify Crew modal with crew selection, optional custom message, and regatta summary

## 0.52.1
- Fix PDF title/content mismatch for crew members viewing a single skipper's schedule
- PDF link now includes skipper param when only one schedule context exists, matching the page title
- Fix PDF crew column showing full names instead of initials when profile pictures can't load
- Use inline avatar SVGs instead of profile image URLs in PDF for reliable rendering
- Add month divider rows to PDF schedule matching the web view's month labels
- Prevent crew badge line wrapping in PDF (check + initials + avatar stay on one line)

## 0.52.0
- Add local filesystem storage fallback when BUCKET_NAME is not set
- Uploads automatically use local disk (UPLOAD_FOLDER) in local dev, S3 in production
- New storage blueprint serves locally stored files at /uploads/ (login required)
- Remove BUCKET_NAME guards so profile pictures and documents work without S3
- Zero configuration needed for local development — just leave BUCKET_NAME empty

## 0.51.0
- Auto-assign random Multiavatar to every new user at creation time
- All user creation points (admin invite, crew invite, registration, CLI commands) generate a unique avatar seed
- Data migration backfills existing users with their email as avatar seed to preserve current avatars
- Profile page preview shows uploaded profile picture when present instead of always showing avatar SVG
- File selection preview in profile settings shows chosen image before saving
- Regenerate button clears file input to avoid conflicting selections

## 0.50.1
- Prioritize uploaded profile pictures over generated avatars across navbar, schedules, user lists, and PDF
- Keep generated avatar visible on crew profile pages while restoring a large top profile icon section
- Update Profile Settings so Regenerate replaces uploaded profile pictures on save and removes old S3 image
- Simplify Profile Settings copy and align avatar preview sizing with crew profile display

## 0.50.0
- Add unique Multiavatar icons to user profiles for visual crew disambiguation (#73)
- Each user gets a deterministic avatar generated from their email address
- Avatars displayed alongside initials in schedule crew badges, PDF, navbar, and all user lists
- Regenerate avatar button in Profile Settings with live preview
- Navbar shows initials + avatar instead of profile picture
- New `avatar_seed` column on User model with database migration

## 0.49.2
- Add month labels centered in the existing schedule divider treatment for Upcoming and Past sections (#56)
- Apply month divider labels in both desktop table and mobile card views
- Emphasize the modified divider line and month label text with bold styling

## 0.49.1
- Clarify profile picture limits in Profile Settings (accepted formats + 10 MB maximum)
- Add explicit profile upload size validation with a clear error message
- Handle oversized profile upload requests gracefully instead of generic failure (`Request Entity Too Large`) (#79)

## 0.49.0
- Add GNU Affero General Public License v3.0 (AGPL-3.0)

## 0.48.1
- Fix profile picture not displaying in navbar avatar and crew profile pages (#69)
- Fix PDF print to only include regattas matching current schedule and RSVP filters (#71)
- Add Skipper column and dynamic title to PDF when viewing All Schedules
- Fix RSVP filter to match any crew member's RSVP, not just the current user's (#72)
- Link skipper names to their profile in Combined Schedules view (#70)
- Rename "All Schedules" to "Combined Schedules" throughout UI and PDF

## 0.48.0
- Add profile picture support in Profile Settings with image upload and preview
- Add optional remove-profile-picture action from Profile Settings
- Validate profile image types (JPG, JPEG, PNG, GIF, WEBP)
- Persist uploaded profile image key on users via new database migration
- Delete user profile image object from storage when an admin deletes that user
- Unified schedule switcher dropdown for skipper+crew users with multiple contexts
- Dropdown shows "All Schedules", "My Schedule", and each skipper's name
- Per-row Edit/checkbox scoped to own regattas (not all skipper regattas)
- Add Regatta and Delete Schedule buttons hidden when viewing another skipper's schedule
- Page title reflects selected schedule context
- Append "'s Schedule" to other skipper names in schedule switcher dropdown
- Add Skipper column to desktop table and mobile cards in "All Schedules" view
- Add RSVP attendance filter with Yes/Maybe/No toggle buttons
- RSVP filter supports multi-select; all checked or none means no filter
- Preserve skipper and RSVP filter state across RSVP submissions

## 0.45.0
- Multi-user skipper/crew model with three roles: Admin, Skipper, Crew
- Skippers own their regatta schedule and can import regattas
- Skippers invite and manage their own crew via "My Crew" page
- Crew members see only their skippers' regattas and can RSVP
- Admins see all regattas across all skippers
- Role-aware navbar: Skippers see "My Crew" + "Import"; Admins see "Users" + "Admin"
- Skipper filter dropdown on home page for users with multiple skippers
- Scoped regatta visibility in iCal feeds and PDF export
- Permission-based access control for regatta CRUD, imports, and RSVP
- New `skipper_crew` association table and `is_skipper`/`invited_by` fields on User
- Registration auto-links new users to their inviting skipper's crew
- Admin can mark invitees as Skippers and toggle `is_skipper` on user edit

## 0.44.1
- Personalize invite email body with inviter's name ("{name}'s crew")
- Set From display name to "Race Crew Network" on all outgoing emails

## 0.44.0
- Add email invite option for crew members on Manage Crew page
- "Send invite via email" checkbox on invite form (when SES is configured)
- Bulk "Resend Invites" for pending users with select-all support
- Graceful fallback to invite link flash if email send fails

## 0.43.3
- Remove TODO.md
- Widen SES IAM policy to allow sending from all verified identities

## 0.43.2
- Fix "Extraction results not found or expired" error in multi-worker deployments (#55)
- Replace in-memory task result dicts with database-backed TaskResult model
- Add automatic cleanup of orphaned task results older than 1 hour

## 0.43.1
- Add dedicated IAM user for SES with Terraform-managed credentials
- Support separate SES_ACCESS_KEY_ID / SES_SECRET_ACCESS_KEY env vars

## 0.43.0
- Add one-click email unsubscribe (RFC 8058) with HMAC-signed links
- Add SES bounce and complaint handling via SNS webhook
- Add email_opt_in field to User model with profile page toggle
- Switch email service to send_raw_email for custom List-Unsubscribe headers
- Add Terraform resources for SNS topic and SES notification config
- Skip sending email to users who have opted out

## 0.42.0
- Add admin email settings page for configuring AWS SES sender address and region
- Add email service module with SES integration (send_email, load/save settings)
- Add test email endpoint to verify SES configuration from admin UI
- Add "Email Settings" link in Admin navigation dropdown

## 0.41.0
- Cache file import results by content hash (SHA-256) to skip AI re-extraction for identical files
- Add "Force re-extract (bypass cache)" checkbox to file import page

## 0.40.0
- Add file upload import: admins can upload PDF, DOCX, or TXT schedule files for AI extraction
- New "Import from File" page with file picker and year input
- Text extraction utilities for PDF (pypdf), DOCX (python-docx), and plain text files
- SSE streaming endpoint for file-based extraction with same preview/confirm flow
- Rename navigation links: "Import from URL" and "Import from File" replace old entries
- Legacy import URLs (import-single, import-multiple, import-schedule) redirect to import-url

## 0.39.0
- Show day(s) of week below regatta dates in schedule views
- Format day ranges as: single day `Sat`, two-day `Sat & Sun`, multi-day `Sat thru Mon`
- Apply day-of-week display in both the main schedule and printable PDF schedule

## 0.38.1
- Moved the Google Analyics tag from the footer below the head

## 0.38.0
- Fix Google Analytics environment gating to disable only for local hosts and tests
- Add warning log when analytics setting cannot be loaded from database
- Add Analytics Settings status banner showing whether GA is enabled or why it is disabled

## 0.37.0
- Remove "TBD" placeholder behavior for regatta boat class and leave class blank when unknown
- Update regatta create/edit and admin import flows to preserve blank boat class values
- Add migration to convert existing `TBD` boat class values to blank and set DB default to blank
- Update calendar summary logic and tests for blank boat class behavior

## 0.36.0
- Add database-backed site settings table for runtime configuration values
- Add admin analytics settings page to manage Google Analytics Measurement ID
- Add Admin navbar dropdown with Analytics Settings menu item
- Inject GA script in base template only when configured and not in development/testing
- Add migration and test coverage for site settings model, admin route access, and GA render behavior

## 0.35.1
- Convert training files from ASCII-formatted text to Markdown (.txt → .md)
- Replace old project name references (thistle-regatta-schedule → race-crew-network)
- Update internal cross-references to use .md file extensions

## 0.35.0
- Add 10-day Flask training curriculum (training/) with 12 text files
- Training materials cover app architecture, models, auth, CRUD, RSVP, file uploads, iCal, Docker, and deployment
- All lessons updated to reflect current codebase at v0.34.2 (Race Crew Network branding, 5 models, 4 blueprints, S3 storage, Lightsail deployment, CI/CD)

## 0.34.2
- Extract JSON-LD description, organizer, address, and URLs for richer AI extraction (fixes missing notes)
- Duplicate detection on document discovery review page with yellow warning rows
- Attaching a duplicate document replaces the existing one instead of creating a copy
- Add responsive design requirement to CLAUDE.md

## 0.34.1
- Fix detail_url fallback to apply to all regattas in multi-regatta imports (source_url was not being saved)
- Fix flaky test cleanup with gc.collect() for SQLAlchemy identity map stale weakrefs

## 0.34.0
- Store source URL on regattas during AI import (detail_url persisted as source_url)
- Source URL field on regatta edit form allows admins to view and update the import source
- "Find Documents" button on edit page discovers NOR/SI/WWW documents via AI from the source URL
- SSE streaming progress in terminal modal during document discovery
- Review page with checkboxes to select which discovered documents to attach
- "Force re-extract" checkbox bypasses cached content for fresh discovery

## 0.33.0
- Cache AI import extraction results per URL to eliminate redundant AI calls on repeat imports
- Cache hit serves instant results with zero token usage and no URL fetch
- "Force re-extract" checkbox on import forms to bypass cache when source page has been updated
- Preview page shows cache info banner with extraction date and re-extract link
- New `ImportCache` database model stores URL, extracted JSON, and timestamp

## 0.32.2
- Add continue-on-error to SARIF steps so transient GitHub outages don't block deployment

## 0.32.1
- Upgrade cryptography 44.0.0 → 46.0.5 (CVE-2026-26007, HIGH)
- Upgrade weasyprint 63.1 → 68.1 (CVE-2025-68616, HIGH, SSRF)

## 0.32.0
- Append Trivy vulnerability scan results to GitHub Actions job summary via $GITHUB_STEP_SUMMARY

## 0.31.2
- Use GHCR as Trivy vulnerability DB source instead of broken mirror.gcr.io default

## 0.31.1
- Update trivy-action from 0.33.1 to 0.34.2 to fix binary install failure

## 0.31.0
- Add container vulnerability scanning with Trivy between build and deploy stages
- Block deployment of images with CRITICAL or HIGH severity vulnerabilities
- Scan results uploaded as GitHub Actions artifact and to GitHub Security tab (SARIF)
- Upgrade base Docker image from python:3.11-slim to python:3.13-slim for fewer CVEs

## 0.30.0
- Enable automated daily database backups with 7-day retention and point-in-time recovery
- Set preferred backup window to 06:00–06:30 UTC (2:00–2:30 AM ET)
- Add final snapshot on database deletion as a safety net
- Enable versioning on Lightsail upload bucket to protect against accidental file deletion

## 0.29.0
- Add SVG favicon with PNG fallbacks for all devices (16x16, 32x32, 180x180 apple-touch-icon, 192x192 and 512x512 android-chrome)
- Remove legacy favicon.ico, consolidate all favicon assets into img/ directory
- Update base.html with proper icon link tags (SVG primary, PNG fallback, apple-touch-icon)
- Fix avatar badge overflow for long initials (min-width, padding, smaller font)
- Add nowrap to crew badges to prevent mid-badge line breaks

## 0.28.0
- Add site summary with feature list to login page (two-column layout, stacks on mobile)
- Serve login page at `/` for anonymous users instead of redirecting to `/login?next=%2F`
- Remove Flask-Login "Please log in" flash message
- Login form wrapped in a Bootstrap card with shadow for visual separation

## 0.27.0
- Make website fully responsive for phone, tablet, and desktop
- Add hamburger menu toggler and collapsible navbar (collapses below 768px)
- Responsive logo sizing: 80px (phone), 120px (tablet), 160px (desktop)
- Mobile card layout for regatta schedule (replaces table on small screens)
- Responsive admin users table with progressive column hiding
- Stack form inputs on small screens (regatta dates, document upload, invite form)
- Wrap button groups with flex-wrap to prevent overflow on narrow screens

## 0.26.1
- Make favicon background transparent using edge flood fill

## 0.26.0
- Navbar redesign: teal pill-shaped buttons for nav links (Home, iCal, Crew, Import)
- Circular teal avatar badge for user initials dropdown
- Nav menu positioned at 2/3 height of header, vertically aligned with logo
- White text on pill buttons with light teal hover effect
- Add logo image and favicon to navbar branding

## 0.25.0
- Add `boat_class` column to Regatta model (free text, defaults to "TBD")
- Class column displayed on main schedule, PDF, and import preview tables
- iCal event summary includes boat class when set (e.g. "Thistle — Midwinters")
- Add/Edit regatta form includes Boat Class field
- AI extraction prompt updated to extract boat class from imported schedules
- Import flows (single, multiple, document review) pass boat_class through all steps

## 0.24.0
- Redesign import UI: split monolithic page into three focused pages (Single Regatta, Multiple Regattas, Paste Schedule Text)
- Navbar dropdown menu replaces single "Import" link for admin users
- Terminal output moved to Bootstrap modal overlay instead of inline div
- Single regatta flow shows editable preview before document discovery
- Shared SSE JavaScript extracted to `import-sse.js` for reuse across pages
- Reusable template partials: terminal modal, preview table
- Old `/admin/import-schedule` URL redirects to multiple regattas page
- Dynamic "Start Over" links return to the correct input page

## 0.23.0
- Two-level document crawl: follows WWW links from detail pages to find NOR/SI on regatta websites
- Clubspot integration: queries clubspot Parse API directly for NOR/SI documents
- Extract JSON data attributes from JS-rendered pages (Vue/React hydration data)
- "Import Single Regatta" button with combined extract + document discovery in one pass
- Separate URL fields for single regatta vs multi-regatta schedule import
- Improved document discovery prompt with explicit regatta portal domain recognition
- Past events shown with warning instead of silently filtered out
- Documents sorted alphabetically (NOR, SI, WWW) in all views
- Crew column wraps for 3+ crew members on main schedule page

## 0.22.0
- Auto-discover NOR/SI/WWW documents during AI schedule import
- AI extracts detail_url for each regatta's individual event page
- "Find Documents & Import" button fetches detail pages and discovers document links
- Live terminal shows real-time progress via SSE streaming as pages are fetched
- Document review page with checkboxes to select which documents to attach
- "Import Without Documents" button preserves original import flow
- Discovered documents created as URL-based Document records on import
- Link URLs preserved in fetched HTML so AI can see href targets

## 0.21.0
- Detect duplicate regattas during AI import preview with warning badges
- Case-insensitive duplicate matching (name + start date) against existing regattas
- Duplicate rows highlighted in yellow and unchecked by default in preview table
- Existing regatta details shown inline so admin can make informed decisions
- Improved confirm-step duplicate check to be case-insensitive

## 0.20.2
- Bulk delete regattas: admin can select multiple regattas via checkboxes and delete them at once
- Select-all checkbox and confirmation dialog for both upcoming and past tables

## 0.20.1
- Extract JSON-LD schema.org Event data from pages that load events via JavaScript
- Automatically filter out past events from import results

## 0.20.0
- AI-powered schedule import: admin page to paste text or URL, extract regattas via Claude API
- Editable preview table with select/deselect before bulk import
- SSRF protection for URL fetching (rejects private/loopback IPs)
- Duplicate detection (same name + start date) on import
- Auto-generates Google Maps links for imported locations
- New admin blueprint with `/admin/import-schedule` routes
- New dependencies: anthropic, requests, beautifulsoup4

## 0.19.0
- Add CloudFront distribution in front of S3 redirect bucket for apex domain HTTPS
- ACM certificate for racecrew.net with DNS validation
- Both https://racecrew.net and http://racecrew.net now redirect to https://www.racecrew.net
- Add ACM and CloudFront permissions to IAM policy
- Increase Terraform workflow timeout to 30 minutes for CloudFront deploys
- Remove stale TF_VAR_secret_key from Terraform workflow

## 0.18.1
- Require INIT_ADMIN_EMAIL and INIT_ADMIN_PASSWORD env vars for first deploy
- Remove random password generation from init-admin command (Lightsail logs not accessible)
- Add admin env vars to deploy workflow and .env.example
- Remove container deployment from Terraform — GitHub Actions owns deploys

## 0.18.0
- Migrate from Lightsail EC2 instance to Container Service for ephemeral deploys
- Add Lightsail Managed MySQL (micro) — automated backups, no container to manage
- Add Lightsail Object Storage (S3-compatible) for persistent file uploads
- File uploads/downloads now use S3 with presigned URLs instead of local disk
- New Terraform resources: container service, managed database, object storage, SSL cert
- Rewrite deploy workflow: AWS CLI container deployment replaces SSH-based deploys
- Remove nginx, certbot, SSH key pair, static IP — container service handles HTTPS
- Simplify docker-compose.yml to web + db for local development only

## 0.17.1
- Update README with GHCR deployment docs, rollback instructions, and emergency fallback

## 0.17.0
- Build and push Docker images to GHCR via GitHub Actions
- Deploy pulls pre-built images instead of building on server
- Zero-downtime deploys (no more stopping containers to free RAM)
- Images tagged with: latest, git SHA, semantic version
- GHA build cache for fast subsequent builds
- Trimmed .dockerignore to reduce build context size

## 0.16.1
- Revert Lightsail instance_name default to avoid destroying deployed instance
- Update IAM policy Route53 zone ID to racecrew.net hosted zone

## 0.16.0
- Rename project from "Thistle Regatta Schedule" to "Race Crew Network"
- Update all user-facing branding (templates, PDF, iCal, filenames)
- Rename database/user from `regatta` to `racecrew`
- Rename Terraform/AWS resources (S3 bucket, instance name, IAM user)
- Update default admin email to `admin@racecrew.net`
- Bump version to 0.16.0

## 0.15.1
- Upgrade Lightsail instance from micro_3_0 (1GB) to small_3_0 (2GB) to resolve OOM issues

## 0.15.0
- Add Let's Encrypt SSL/HTTPS via certbot Docker sidecar container
- Automatic certificate renewal every 12 hours with nginx reload every 6 hours
- HTTP to HTTPS redirect with HSTS header
- Custom nginx entrypoint with SSL auto-detection (HTTP-only mode when no certs)
- One-time `scripts/init-ssl.sh` for initial certificate provisioning
- DOMAIN_NAME environment variable added to deployment workflow

## 0.14.0
- Migrated non-sensitive GitHub Secrets to GitHub Variables
- Fixed deploy SSH timeout with keepalive settings
- Fixed buildx session timeout by pre-pulling base image
- Fixed deploy OOM by stopping containers before build
- Increased deploy workflow timeout to 15 minutes
- Added versioning requirements to CLAUDE.md
- Added branching workflow rules to CLAUDE.md (never push directly to master)

## 0.13.0
- Terraform infrastructure-as-code for AWS Lightsail (instance, static IP, firewall)
- GitHub Actions deploy workflow: auto-deploys on push to master via SSH
- GitHub Actions Terraform workflow: plans on PR, applies on merge to master
- Dedicated IAM user and policy with least-privilege permissions
- S3 backend for Terraform state with versioning and public access block
- User-data script bootstraps instance with Docker, Docker Compose, and git
- All secrets stored in GitHub Secrets, nothing hardcoded in code
- Updated README with full CI/CD setup, infrastructure, and deployment docs

## 0.12.0
- Replaced broken Print button with server-side PDF generation using WeasyPrint
- PDF button opens a clean, print-ready PDF of the regatta schedule in a new tab
- PDF includes upcoming and past sections with crew RSVP status
- Added WeasyPrint system dependencies to Dockerfile

## 0.11.0
- Crew RSVP sorting: Yes first, No second, Maybe last, then alphabetically within each group
- Custom Jinja2 template filter (sort_rsvps) for consistent ordering
- Home button in navbar
- Version number displayed in footer on all pages
- Location links styled black

## 0.10.0
- RSVP symbols moved to front of initials with space (e.g. "&#10003; CE" instead of "CE&#10003;")
- Crew initials are clickable links to crew member profile page
- Hover over initials shows crew member's full name
- Phone number field added to user profiles
- Phone number editable in self profile and admin edit user
- Profile view page shows name, email, phone, and role
- Version 0.10.0

## 0.9.0
- Added VERSIONS.md with full version history
- RSVP display: checkmark for Yes, X for No, ? for Maybe next to crew initials
- Print button on main page with print-friendly stylesheet

## 0.8.1
- iCal subscribe link is now clickable in the flash message
- Google Maps link auto-generated from location text when left blank (override by pasting custom URL)
- Documents support URL or file upload (NOR, SI, WWW types)
- URL-based docs open directly in new tab

## 0.8.0
- iCal calendar subscription feed for iPhone/calendar apps
- Per-user secret token for unauthenticated calendar access
- Events include location, notes, crew RSVP status
- "iCal" link in navbar generates subscription URL

## 0.7.1
- Admin can edit any user (name, initials, email, password, admin role)
- Edit button on crew management page
- Profile settings dropdown under initials in navbar
- Users can change their own name, initials, email, and password
- Renamed "Date" column to "Date(s)"

## 0.7.0
- README with local development and testing instructions
- AWS Lightsail deployment instructions (Container Service and Instance options)
- Backup instructions for database and uploaded documents

## 0.6.0
- Dockerfile with Python 3.11-slim and MySQL client libraries
- docker-compose.yml with web (Flask/Gunicorn), db (MySQL 8), and nginx services
- Nginx reverse proxy configuration
- Gunicorn configuration (2 workers)
- Entrypoint script runs database migrations before starting
- Initial Alembic migration for all tables

## 0.4.0
- Upload NOR/SI PDFs to local disk with UUID-based filenames
- Download documents with original filename preserved
- Admin-only upload and delete; all authenticated users can download

## 0.3.0
- Main page with regatta table sorted by date (upcoming and past sections)
- Admin: add, edit, delete regattas
- Crew: Yes/No/Maybe RSVP dropdown per regatta
- Color-coded crew initials badges
- Location links to Google Maps
- Past regattas shown grayed out

## 0.2.0
- Login and logout with Flask-Login
- Invite-based crew registration (admin generates link, crew sets name/initials/password)
- Admin user management page (invite, view, delete crew)
- CSRF protection via Flask-WTF
- Base template with Bootstrap 5 navbar

## 0.1.0
- Flask app factory with SQLAlchemy and Flask-Migrate
- MySQL database models: users, regattas, documents, rsvps
- Configuration from environment variables
- `flask create-admin` CLI command for initial setup
- Project standards in CLAUDE.md
- Git repository initialized with .gitignore
