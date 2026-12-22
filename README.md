# Race Crew Network

A simple web app for organizing sailing events. Track dates, locations, NOR/SI documents, and crew availability with Yes/No/Maybe RSVPs.

## Features

- **Multi-user roles**: Admin (site-wide), Skipper (owns schedule + crew), Crew (views + RSVPs)
- Single-page event table sorted by date, scoped to user's visible events
- Schedule sections collapse with arrows (V open, ^ closed). **Upcoming** and this year's **Past YYYY** start open and toggle independently (`?hide_upcoming=1`, `?hide_past=1`). Each older year is one closed line; opening one (`?past_year=YYYY`) shows only that year and closes everything else. Applies to the schedule page and the public schedule page; Print PDF matches what's on screen (collapsed sections are left out)
- **Notify Crew via Email** appears only under Upcoming and uses the events ticked there
- Skippers manage their own crew and import their own event schedule
- Crew members see their skippers' events with skipper filter dropdown
- Location links to Google Maps
- Upload/download NOR and SI PDFs (stored in S3)
- Profile pictures with S3 storage, displayed in navbar and crew profiles
- Crew RSVP (Yes / No / Maybe) with color-coded initials and unique Multiavatar icons
- Skippers can set crew RSVP on their behalf via clickable crew badges with "+" to add missing crew: pick Yes / Maybe / No / Remove, then **Save** (or Cancel). Saving happens in the background: the badge updates in place and a short confirmation appears, with no page reload
- RSVP emails (to the skipper, or to crew when the skipper changes their RSVP) are sent in a background thread after the response, so saving an RSVP never waits on SES. Set `BACKGROUND_TASKS=false` to send them inline (tests do this)
- AI-powered schedule import: paste text or URL, Claude extracts events for review and bulk import, with auto-discovery of NOR/SI/WWW documents from event detail pages and event websites (including clubspot Parse API integration)
- Admin: manage all users, site settings, invite skippers
- Skipper: add/edit/delete own events, upload documents, invite crew (with name/initials/phone), import schedules, set crew RSVP, resend invitations
- Crew: view skipper's schedule, download docs, set RSVP, receive email when skipper changes their RSVP
- AI usage tracking with cost statistics dashboard, monthly budget cap, and automatic 80% budget alert
- Email rate limiting with queueing, admin alerts, and statistics dashboard (SES quota, send statistics and SES costs; the SES IAM user gets read-only `ses:GetSendQuota`, `ses:GetSendStatistics` and `ce:GetCostAndUsage` from Terraform. Cost Explorer charges $0.01 per request, about 2¢ per page view)
- Email-based password reset with secure token expiry
- Invite-based registration (no public sign-up)

## Tech Stack

- Python 3.13, Flask, SQLAlchemy, Flask-Login
- MySQL 8 (Lightsail Managed Database in production)
- Gunicorn
- Docker Compose (local dev)
- Bootstrap 5 (fully responsive — phone, tablet, desktop)
- GitHub Container Registry (GHCR) for container images
- GitHub Actions for CI/CD

## Architecture

```
Production:
  Lightsail Container Service (Micro) ─── Lightsail Managed MySQL (Micro)
         │                                         │
         ├── GHCR image (Flask/Gunicorn)           └── Automated backups
         ├── Built-in HTTPS + custom domain (www.racecrew.net)
         └── Lightsail Object Storage (S3) ── file uploads

  CloudFront + ACM ─── S3 redirect bucket
         │                    │
         ├── SSL for racecrew.net (naked domain)
         └── 301 redirect → https://www.racecrew.net

Local Development:
  docker-compose up
         │
         ├── web (Flask/Gunicorn)
         └── db (MySQL 8)
```

---

## Local Development & Testing

### Prerequisites

- Python 3.11+
- MySQL 8 installed locally
- Docker and Docker Compose (optional, for containerized dev)

### Quick Start (dev script)

```bash
git clone <your-repo-url>
cd race-crew-network
cp .env.example .env
```

Edit `.env` and set `SECRET_KEY` (required: the app refuses to start with an
empty key or the `.env.example` placeholder; generate one with
`python3 -c 'import secrets; print(secrets.token_hex(32))'`), `INIT_ADMIN_EMAIL`, `INIT_ADMIN_PASSWORD`, and
optionally `ANTHROPIC_API_KEY` for the AI schedule import feature. Leave
`BUCKET_NAME` empty to use local filesystem storage for uploads (files are saved
to the `uploads/` directory); set it to an S3 bucket name for production.
Don't set `DATABASE_URL` in `.env`: `docker-compose.yml` builds it from
`MYSQL_USER`, `MYSQL_PASSWORD` and `MYSQL_DATABASE`, so the app always uses
the password the MySQL container was created with (`./dev.sh` sets its own).
Keep `MYSQL_PASSWORD` free of `@`, `:` and `/`.

Session cookies are `Secure` (HTTPS-only), `HttpOnly` and `SameSite=Lax` by default.
Local development runs over plain http, so `docker-compose.yml` and `./dev.sh` set
`SESSION_COOKIE_SECURE=false`; production leaves it unset.

```bash
./dev.sh start
```

This handles everything: creates a virtual environment, installs dependencies,
creates the MySQL database, runs migrations, creates the admin account, and
starts Flask on port 5001. Open http://localhost:5001 and log in.

#### Dev script commands

| Command | Description |
|---------|-------------|
| `./dev.sh start` | Install deps, migrate DB, start Flask (idempotent) |
| `./dev.sh stop` | Stop the Flask server |
| `./dev.sh restart` | Stop and start |
| `./dev.sh reset-db` | Drop DB, recreate, migrate, create admin |
| `./dev.sh status` | Check if Flask is running and DB is accessible |
| `./dev.sh cleanup` | Full teardown: stop server, drop DB, remove .venv |
| `./dev.sh logs` | Tail Flask output |

Set `DEV_PORT` to use a different port (default: 5001).

### Docker Compose (alternative)

```bash
docker compose up --build
```

This starts 2 containers:
- **web** — Flask app on Gunicorn (port 8000 internal, port 80 exposed)
- **db** — MySQL 8 (port 3306 internal)

The app automatically runs database migrations on startup: `entrypoint.sh` runs
`flask prepare` (migrations, then creates the admin from `INIT_ADMIN_*` if none
exists, in one process), then starts gunicorn. On the Lightsail micro plan this takes
about half a minute, so the deploy's health check allows 6 failed checks (3 minutes)
before Lightsail gives up.

Local `uploads/` is excluded from the image. The image defines an unprivileged `app`
user (uid 10001) but still runs as root. The `USER` switch was turned off in v0.81.8
after failed deploys that turned out to be a startup/health-check race (fixed in
v0.81.11), so it can be retried.

```bash
docker compose exec web flask create-admin
```

You'll be prompted for email, password, display name, and initials.

Open http://localhost and login with your admin credentials.

### Invite crew

1. Go to **My Crew** in the navbar
2. Enter the crew member's name, initials, email, and optionally phone number
3. Click **Invite** (optionally send invite via email)
4. They click the invite link, confirm their name/initials, set a password, and they're in
5. Use the **Resend** button next to pending crew to re-send the invite (once per day)

### Browser testing (Claude in Chrome)

Alongside `pytest`, Claude Code can smoke-test the running app in your own Chrome
using the project skill in `.claude/skills/browser-test/`.

One-time setup:
1. Install the **Claude in Chrome** extension and sign in with your Claude account
2. In Claude Code run `/chrome` (or start with `claude --chrome`) to connect it
3. In the extension, allow access to `localhost`

Then run `/browser-test` in Claude Code. It builds your working tree with
`docker compose up --build`, confirms `http://localhost/version` matches the
code's version, logs in with `INIT_ADMIN_EMAIL` / `INIT_ADMIN_PASSWORD` from
`.env`, walks the core flows (schedule, regatta create/edit/delete, RSVP, crew
RSVP modal, admin pages), focuses on pages changed on the current branch, checks
phone/tablet/desktop widths (plus a 768–1200px breakpoint sweep) and console
errors, and prints a pass/fail report. It creates and deletes a throwaway
`BROWSER-TEST <timestamp>` regatta (and an `@example.test` crew member on an
empty database), and never sends email or calls the AI import. It's required,
alongside `pytest`, before any PR that changes app code, templates or routes.

### Other Claude Code skills

Project skills in `.claude/skills/` cover the repetitive workflows from `AGENTS.md`.
Tests (`pytest` and `/browser-test`) run in the `test-runner` subagent
(`.claude/agents/test-runner.md`, Sonnet at low effort), which only runs and reports
and never edits code. Before shipping, `/release` has the `code-reviewer` subagent
(`.claude/agents/code-reviewer.md`, Sonnet at low effort, read-only) review the branch diff
for bugs, security issues and missing tests or migrations. Everything else runs in the main
session:

| Skill | Use it to |
| --- | --- |
| `/release` | Ship a `feature/`, `fix/` or `deps/` branch: version bump, `VERSIONS.md` (incl. the `## Unreleased` / `### Security` convention), lint, `pytest`, `/browser-test` (only when app code, templates, routes or static files changed), then commit → PR → merge → tag → cleanup → `/verify-deploy`, all without stopping to ask (stops only on a failure) |
| `/verify-deploy` | After a tag, watch the deploy run and confirm `https://www.racecrew.net/version` and the footer show the new version |
| `/new-migration` | Write an Alembic migration in the repo's style (next sequential revision ID) and check upgrade → downgrade → upgrade against the local Docker MySQL |
| `/security-fix` | Resolve an open `security/vulnerability-scan` issue or Dependabot alert on a `deps/` branch, verified with `pytest` and a local Trivy scan |

### Stop

```bash
./dev.sh stop          # dev script
docker compose down    # Docker
docker compose down -v # Docker + wipe database volume
```

---

## CI/CD Setup (GitHub Actions + Terraform)

Before deploying infrastructure, create a dedicated IAM user with least-privilege
permissions. This user is used by GitHub Actions and Terraform — never use your
personal or root AWS credentials.

### Prerequisites

- AWS CLI installed and configured with admin credentials (`aws configure`)
- GitHub CLI authenticated (`gh auth login`)

### 1. Create IAM user

```bash
aws iam create-user --user-name race-crew-deploy
```

### 2. Create IAM policy

The policy file (`iam-policy.json`) is included in the repo root. Create the policy:

```bash
aws iam create-policy \
  --policy-name race-crew-deploy \
  --policy-document file://iam-policy.json
```

### 3. Attach policy to user

```bash
# Get your account ID
aws sts get-caller-identity --query Account --output text

# Attach the policy (replace <ACCOUNT_ID> with the value above)
aws iam attach-user-policy \
  --user-name race-crew-deploy \
  --policy-arn arn:aws:iam::<ACCOUNT_ID>:policy/race-crew-deploy
```

### 4. Generate access keys

```bash
aws iam create-access-key --user-name race-crew-deploy
```

Save the output — the `SecretAccessKey` is only shown once.

### 5. Store credentials in GitHub Secrets

```bash
gh secret set AWS_ACCESS_KEY_ID
gh secret set AWS_SECRET_ACCESS_KEY
```

You'll be prompted to paste each value.

### Verify setup

```bash
aws iam get-user --user-name race-crew-deploy
aws iam list-attached-user-policies --user-name race-crew-deploy
gh secret list
```

---

## Infrastructure (Terraform)

Infrastructure is managed with Terraform in the `terraform/` directory. Terraform
provisions Lightsail Container Service, Managed MySQL, Object Storage, and DNS.

**Resources provisioned:**
- Lightsail Container Service (`micro` — $10/mo)
- Lightsail Managed MySQL (`micro_1_0` — $15/mo, automated backups)
- Lightsail Object Storage (`small_1_0` — $1/mo, file uploads)
- SSL certificate with DNS validation (Lightsail, for www subdomain)
- ACM certificate with DNS validation (for naked domain)
- CloudFront distribution (naked domain HTTPS → S3 redirect → www)
- S3 bucket (redirect-only, no content)
- Route 53 DNS records (CNAME for www, A-alias for apex → CloudFront, cert validation)
- Bucket access key for app-to-S3 authentication

### First-time setup

Complete the [CI/CD Setup](#cicd-setup-github-actions--terraform) section above first.

#### 1. Create the S3 state bucket

```bash
aws s3api create-bucket \
  --bucket race-crew-tfstate \
  --region us-east-1

aws s3api put-bucket-versioning \
  --bucket race-crew-tfstate \
  --versioning-configuration Status=Enabled

aws s3api put-public-access-block \
  --bucket race-crew-tfstate \
  --public-access-block-configuration \
    BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true

# Encrypt at rest (SSE-S3) and refuse plain-HTTP access
aws s3api put-bucket-encryption \
  --bucket race-crew-tfstate \
  --server-side-encryption-configuration \
    '{"Rules":[{"ApplyServerSideEncryptionByDefault":{"SSEAlgorithm":"AES256"}}]}'

aws s3api put-bucket-policy --bucket race-crew-tfstate --policy '{
  "Version": "2012-10-17",
  "Statement": [{
    "Sid": "DenyInsecureTransport", "Effect": "Deny", "Principal": "*",
    "Action": "s3:*",
    "Resource": ["arn:aws:s3:::race-crew-tfstate", "arn:aws:s3:::race-crew-tfstate/*"],
    "Condition": {"Bool": {"aws:SecureTransport": "false"}}
  }]
}'
```

The state holds secrets (database password, bucket keys), so the bucket is private,
versioned, encrypted and HTTPS-only. Terraform locks the state with a lock file next to
it (`use_lockfile`, Terraform **1.10 or newer**; CI pins 1.17.3), so two runs can't
write it at once; no DynamoDB table is needed. The lock is a
`lightsail/terraform.tfstate.tflock` object in the same bucket, so the CI IAM user needs
`s3:PutObject` and `s3:DeleteObject` there (`iam-policy.json` grants them on
`race-crew-tfstate/*`); losing those shows up as a lock error in CI. After pulling a
backend change, run `terraform init -reconfigure` once locally (CI starts fresh). If a
crashed run leaves a stale lock, `terraform force-unlock <LOCK_ID>` clears it.

Upgrading Terraform rewrites the state in the newer format, and older versions can't
read it back (the state moved from 1.7.5 to 1.17.3 in v0.81.9). To roll back, restore an
earlier state version from the bucket's version history.

#### 2. Store secrets in GitHub

```bash
# App secrets
gh secret set SECRET_KEY --body "$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
gh secret set MYSQL_PASSWORD --body "$(python3 -c 'import secrets; print(secrets.token_hex(16))')"
```

#### 3. Store GitHub Variables

```bash
gh variable set DOMAIN_NAME --body "racecrew.net"
gh variable set MYSQL_DATABASE --body "racecrew"
gh variable set MYSQL_USER --body "racecrew"
```

#### 4. Run Terraform

```bash
cd terraform
terraform init
terraform apply \
  -var "db_password=<MYSQL_PASSWORD>" \
  -var "secret_key=<SECRET_KEY>" \
  -var "domain_name=racecrew.net" \
  -var "route53_zone_id=<ZONE_ID>"
```

#### 5. Store Terraform outputs in GitHub

After `terraform apply`, capture the outputs and store them:

```bash
gh variable set CONTAINER_SERVICE_NAME --body "race-crew-network"
gh variable set DB_ENDPOINT --body "$(terraform output -raw database_endpoint):$(terraform output -raw database_port)"
gh variable set BUCKET_NAME --body "$(terraform output -raw bucket_name)"
gh secret set BUCKET_ACCESS_KEY_ID --body "$(terraform output -raw bucket_access_key_id)"
gh secret set BUCKET_SECRET_ACCESS_KEY --body "$(terraform output -raw bucket_secret_access_key)"
```

#### 6. Trigger the first deploy

```bash
gh workflow run deploy.yml
```

#### 7. Get admin credentials

The app auto-generates admin credentials on first boot. Check the container logs
in the Lightsail console or via AWS CLI:

```bash
aws lightsail get-container-log \
  --service-name race-crew-network \
  --container-name web
```

### Managing infrastructure

After initial setup, edit files in `terraform/` and push to `master`. The Terraform
workflow runs plan and apply automatically.

`terraform.yml` runs with least privilege:
- **Token:** `GITHUB_TOKEN` is read-only (`permissions: contents: read`).
- **Run queues:** PR plans queue per PR, and master runs (plan and apply) queue
  separately, so a PR run can never cancel a pending master apply. The S3 state lock
  keeps overlapping runs off the state at the same time.
- **Pull requests:** a PR that touches `terraform/` gets a **plan** only, and only
  when it comes from a branch in this repo. Fork PRs are skipped, because their code
  must never run with our AWS keys: Terraform can execute code during `plan`.
- **Secrets:** the AWS keys and `MYSQL_PASSWORD` go only to the init, plan and apply
  steps, never to the job as a whole or to third-party actions.
- **Apply:** happens only on `master` (push or manual run).

Anyone with write access can run their branch's Terraform with these secrets, so only
grant write access to people trusted with production.

To make changes locally:

```bash
cd terraform
terraform plan \
  -var "db_password=<MYSQL_PASSWORD>" \
  -var "secret_key=<SECRET_KEY>" \
  -var "domain_name=racecrew.net" \
  -var "route53_zone_id=<ZONE_ID>"
```

To tear down everything:

```bash
cd terraform
terraform destroy \
  -var "db_password=<MYSQL_PASSWORD>" \
  -var "secret_key=<SECRET_KEY>" \
  -var "domain_name=racecrew.net" \
  -var "route53_zone_id=<ZONE_ID>"
```

---

## Deployment

Every push to `master` triggers automatic deployment via GitHub Actions. The
workflow has three stages:

1. **Build & Push** — Builds the Docker image in GitHub Actions using BuildKit
   (no layer cache, so `apt-get upgrade` always pulls current Debian patches),
   then pushes to GHCR with these tags:

   | Tag | Meaning |
   |---|---|
   | `0.76.0` | The original release build — **immutable**, only pushed on the first build of a version and never pruned. Use for rollback. |
   | `0.76.0-20261103` | Nightly security rebuild of that version on that date |
   | `latest` | The image currently deployed (scanned nightly) |
   | Git SHA (e.g. `065d419e...`) | Exact push build — this is what a push deploy deploys |
2. **Scan Image** — Runs Trivy vulnerability scanner against the pushed image.
   Blocks deployment if CRITICAL or HIGH severity vulnerabilities are found
   (unfixed CVEs are ignored). Results are uploaded as a GitHub Actions artifact
   and to the GitHub Security tab in SARIF format.
3. **Deploy** — `lightsail-deploy.yml` (a reusable workflow) creates a new
   container service deployment with the SHA-tagged image and environment
   variables from GitHub Secrets/Variables (passed to the step as environment
   variables and turned into JSON with `jq`, so secrets are never pasted into the
   script; the MySQL user and password are URL-encoded), then **verifies** it: waits for the
   deployment to become `ACTIVE`, checks it runs the expected image, checks
   the public URL responds, and polls `GET /version` until it reports the
   version from `app/__init__.py` (fails the deploy if it never matches).

`GET /version` is a public endpoint returning only `{"version": "X.Y.Z"}` (the
same version shown in the page footer). After merging and tagging, run
`/verify-deploy` in Claude Code to watch the deploy run and confirm
`https://www.racecrew.net/version` serves the new release.

Commits that only change `VERSIONS.md` don't trigger a deploy.

The container service handles HTTPS termination, health checks, and rolling
deployments automatically. No SSH, nginx, or certbot required.

### SES bounce and complaint webhook

`POST /webhooks/ses` receives SES bounce and complaint notifications from an SNS
topic and opts the affected address out of email. Every request must carry a valid
AWS SNS signature (the signing certificate must come from
`https://sns.<region>.amazonaws.com`) **and** come from the topic in
`SES_SNS_TOPIC_ARN`; anything else gets `403`. Subscription confirmations are only
followed to SNS hosts.

`SES_SNS_TOPIC_ARN` is required: without it every webhook call is rejected (and
logged as an error), because a signature alone only proves the message came from
*some* SNS topic. Production reads it from the `SES_SNS_TOPIC_ARN` GitHub variable:

```bash
gh variable set SES_SNS_TOPIC_ARN --body "arn:aws:sns:us-east-1:<account-id>:<topic-name>"
```

**Finding the ARN.** Ask SES which topic it sends the domain's bounces to, then check
that topic is subscribed to the webhook:

```bash
aws ses get-identity-notification-attributes --identities racecrew.net \
  --query 'NotificationAttributes."racecrew.net".BounceTopic' --output text
aws sns list-subscriptions-by-topic --topic-arn <arn> \
  --query 'Subscriptions[].[Protocol,Endpoint]' --output text
```

**Setting up the AWS side** (only needed if the wiring is ever lost or rebuilt):

1. Create an SNS topic (e.g. `ses-bounce-complaint`) in the SES region:
   `aws sns create-topic --name ses-bounce-complaint`
2. Point SES bounce and complaint notifications for the domain at it:
   ```bash
   aws ses set-identity-notification-topic --identity racecrew.net \
     --notification-type Bounce --sns-topic <arn>
   aws ses set-identity-notification-topic --identity racecrew.net \
     --notification-type Complaint --sns-topic <arn>
   ```
3. Set the `SES_SNS_TOPIC_ARN` variable (above) and deploy, **then** subscribe the
   webhook. The app confirms the subscription itself, but only once it accepts the topic:
   `aws sns subscribe --topic-arn <arn> --protocol https
   --notification-endpoint https://www.racecrew.net/webhooks/ses`

### Nightly security scan

`vulnerability-scan.yml` runs every night at 06:00 UTC and fixes what it can
without any interaction:

```
Trivy scan of :latest (HIGH/CRITICAL) + open MEDIUM+ Dependabot alerts
  │
  ├─ nothing found ──────────────► done (closes any open scan issue)
  │
  └─ found ─► rebuild :<version>-<YYYYMMDD> (no cache, master +
              Dependabot security PRs) ─► rescan
                 │
                 ├─ still vulnerable ─────────► open/update GitHub issue, no deploy
                 │
                 └─ clean ─► pytest inside the rebuilt image
                               │
                               ├─ fail ───────► open/update GitHub issue, no deploy
                               │
                               └─ pass ─► deploy + verify ─► move :latest
                                           ─► merge the Dependabot PRs
                                           ─► bot PR adds a line under
                                              "## Unreleased" in VERSIONS.md
```

- A rebuild picks up patched Debian packages (`apt-get upgrade`) and the latest
  versions allowed by `>=` floors in `requirements.txt`.
- Dependabot security PRs (configured in `.github/dependabot.yml`: pip only,
  grouped, no routine version updates) are merged into the rebuild if they
  touch nothing but `requirements.txt`. A Dependabot alert counts as fixed when
  the rebuilt image has its patched version. After a successful deploy the PRs
  are merged to `master`; if they can't fix it (or no PR exists yet), it ends up
  in the issue.
- The issue (label `security/vulnerability-scan`) is the only thing that needs
  you. Fix it on a `deps/<name>` branch (no version bump; add a line under
  `## Unreleased` → `### Security`). Once the next scan is clean the issue
  closes itself.
- If the findings haven't changed since the issue was last updated, the nightly
  run doesn't rebuild again.

### Claude model check

`claude-model-check.yml` runs every Monday at 07:00 UTC (and on demand) and
checks the model in `CLAUDE_MODEL` (`app/admin/ai_service.py`) with
`scripts/check_claude_model.py`:

- **Available?** `models.retrieve` on the Anthropic Models API (no tokens used;
  uses the `ANTHROPIC_API_KEY` repo secret).
- **Deprecated?** Looks the model up on Anthropic's
  [model deprecations](https://platform.claude.com/docs/en/about-claude/model-deprecations)
  page. Models are deprecated at least 60 days before retirement, so this is the
  advance warning.

If the model is gone, Deprecated or Retired, it opens an issue labelled
`ai/model-check` (comments on it if the status changes, and closes it once the
model is available and Active again). Inconclusive runs (API or page
unreachable) only show a warning. To fix: pick a replacement, update
`CLAUDE_MODEL` and the pricing constants in `ai_service.py` on a `fix/` branch,
and `/release`.

Test the issue path: `gh workflow run claude-model-check.yml -f model=claude-sonnet-4-5`.
Locally: `.venv/bin/python scripts/check_claude_model.py [--model <id>]`.
- Run it manually with `gh workflow run vulnerability-scan.yml`. To exercise the
  whole loop on a clean image: `gh workflow run vulnerability-scan.yml -f force_rebuild=true`.

**One-time setup:**
- Secret `DEPENDABOT_ALERTS_TOKEN` — a fine-grained personal access token
  limited to this repository with **Dependabot alerts: Read-only**
  (`GITHUB_TOKEN` can't read Dependabot alerts). Renew it before it expires.
- Settings → Actions → General → **Allow GitHub Actions to create and approve
  pull requests** (for the `VERSIONS.md` PR).
- Dependabot alerts and security updates enabled (Settings → Code security).
  Routine Dependabot version updates are intentionally off
  (`open-pull-requests-limit: 0` in `.github/dependabot.yml`).

### Container images

Images are stored in GHCR at:

```
ghcr.io/chris-edwards-pub/race-crew-network
```

Since the repo is public, the images are public too — no authentication is
needed to pull them.

Browse published images at:
https://github.com/chris-edwards-pub/race-crew-network/pkgs/container/race-crew-network

### Manual deploy

```bash
gh workflow run deploy.yml
```

To deploy a specific branch:

```bash
gh workflow run deploy.yml -f branch=feature/my-branch
```

### Check deploy status

```bash
gh run list --workflow=deploy.yml
```

### Roll back to a specific version

Deploy a previous image tag by creating a new container service deployment:

```bash
aws lightsail create-container-service-deployment \
  --service-name race-crew-network \
  --containers '{"web": {"image": "ghcr.io/chris-edwards-pub/race-crew-network:<SHA_OR_VERSION>", ...}}'
```

Or re-run a previous successful workflow from the GitHub Actions UI.

---

## DNS Setup

DNS is managed by Terraform via Route 53:

- **www.racecrew.net** — CNAME to the Lightsail Container Service. HTTPS is
  handled by a Lightsail-managed SSL certificate with automatic DNS validation
  and renewal.
- **racecrew.net** (naked domain) — A-alias to a CloudFront distribution that
  terminates SSL using an ACM certificate, then forwards to an S3 redirect
  bucket which returns a 301 to `https://www.racecrew.net`.

---

## Cost

| Component | Monthly Cost |
|-----------|-------------|
| Lightsail Container Service (Micro) | $10 |
| Lightsail Managed MySQL (micro_1_0) | $15 |
| Lightsail Object Storage (small_1_0) | $1 |
| S3 state bucket | ~$0 |
| ACM certificate (apex domain) | $0 |
| CloudFront (apex redirect) | $0 (free tier) |
| GitHub Actions | $0 (free tier) |
| GHCR container images | $0 (free for public repos) |
| **Total** | **~$26/mo** |

---

## Backups

### Database

Lightsail Managed MySQL includes automated daily backups with 7-day retention.
Point-in-time restore is available through the Lightsail console or API.

### Uploaded Documents

File uploads are stored in Lightsail Object Storage (S3-compatible) and persist
across container redeployments. Consider enabling bucket versioning for
additional protection.

---

## License

This project is licensed under the [GNU Affero General Public License v3.0 (AGPL-3.0)](LICENSE).

The AGPL-3.0 is the strongest copyleft open source license. It requires that anyone who modifies this software — including running it as a network service — must release their modified source code under the same license.
