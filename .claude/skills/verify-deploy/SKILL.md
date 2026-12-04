---
name: verify-deploy
description: After a PR is merged to master and tagged, watch the "Deploy to Lightsail" GitHub Actions run and confirm production (https://www.racecrew.net) serves the new version via GET /version and the page footer. Use after merge + tag, or when the user asks whether the new version is deployed/live.
---

# Verify deploy

Confirm the release just merged is what production is running. Read-only: never re-run,
cancel, or trigger workflows, and never log in to production, without asking the user.

## 1. Expected version and merge commit

```bash
git checkout master && git pull -q origin master
EXPECTED=$(grep -oE '__version__ = "[^"]+"' app/__init__.py | cut -d'"' -f2)
SHA=$(git rev-parse HEAD)
```

Confirm `git tag --points-at "$SHA"` includes `v$EXPECTED`; if not, tell the user (the tag
step may have been missed) but continue.

## 2. Watch the deploy run

```bash
gh run list --workflow deploy.yml --branch master --commit "$SHA" \
  --json databaseId,status,conclusion,url --limit 1
```

- No run yet: wait ~30s and retry a few times. A commit that only changes `VERSIONS.md`
  doesn't deploy; if that's the case, say so and stop.
- Running/queued: wait with `run_in_background: true` (a deploy takes ~5–15 min, longer if a
  Lightsail deployment was already in progress), then wait for the completion notification.
  Don't use `gh run watch --exit-status`: it exits 1 on a transient GitHub API 502 even when
  the run is fine. Use a loop that ignores API errors:

  ```bash
  for i in $(seq 1 120); do
    S=$(gh run view <id> --json status,conclusion -q '.status+" "+.conclusion' 2>/dev/null) \
      && case "$S" in completed*) echo "run: $S"; break;; esac
    sleep 20
  done
  ```
- Failed: show `gh run view <id> --log-failed | tail -40`, name the failing job (build, Trivy
  scan, deploy, or the `/version` check), and stop. Do not retry the run without asking.

The workflow's "Verify deployment is live" step already checks the image is ACTIVE and that the
Lightsail URL's `/version` matches. The checks below confirm the public domain too.

## 3. Check the public domain

```bash
curl -s --max-time 15 https://www.racecrew.net/version
```

Expect `{"version":"<EXPECTED>"}`. If it differs, retry up to ~6 times, 20s apart (use a
background `until` loop or Monitor, not foreground sleep). A 404 means the deployed build predates
the `/version` endpoint (< 0.79.0); fall back to the footer check.

## 4. Footer check (if Claude in Chrome is connected)

Load the `claude-in-chrome` / `anthropic-skills:chrome-browser` skill, open a **new tab** at
`https://www.racecrew.net/login`, read the footer text `Race Crew Network vX.Y.Z`
(e.g. `get_page_text` or `find` "footer version"), then close the tab. No login and no clicks
beyond that. If Chrome isn't connected, use
`curl -s https://www.racecrew.net/login | grep -o 'Race Crew Network v[0-9.]*'` instead.

## 5. Report

| Check | Result |
| --- | --- |
| Deploy run | ✅/❌ + run URL |
| CI `/version` gate | passed / failed / not reached |
| `https://www.racecrew.net/version` | live value |
| Footer | live value |
| Matches `v<EXPECTED>` | ✅/❌ |

On a mismatch after a successful run, suggest likely causes (CDN/browser cache, an older
deployment re-activated, a concurrent nightly security deploy) and the rollback/redeploy commands
from README "Roll back to a specific version"; don't run them without the user's OK.
