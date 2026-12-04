---
name: security-fix
description: Resolve a Race Crew Network vulnerability the nightly scan couldn't fix on its own — read the open `security/vulnerability-scan` issue (Trivy CVEs, Dependabot alerts/PRs), fix it on a deps/ branch (merge the Dependabot PR, raise a requirements floor/pin, rebuild for OS packages, or a justified .trivyignore entry), verify with pytest and a local Trivy scan, record it under VERSIONS.md Unreleased → Security, then hand off to /release. Use when the user asks to fix a CVE, a Dependabot alert or the scan issue, or runs /security-fix.
---

# Security fix

The nightly `vulnerability-scan.yml` (06:00 UTC) scans the deployed `:latest` image with Trivy
(HIGH/CRITICAL) and reads the open MEDIUM+ Dependabot alerts. If a rebuild plus eligible Dependabot PRs fix
everything, it deploys by itself and opens a bot PR for VERSIONS.md (see README "Nightly
security scan"). This skill is for when it **couldn't**: an issue labelled
`security/vulnerability-scan` is open and nothing was deployed.

Ask before anything that posts to GitHub (merging, commenting, closing), and before pytest.

## 1. Read the findings

```bash
gh issue list --label security/vulnerability-scan --state open
gh issue view <n> --comments
gh api "repos/{owner}/{repo}/dependabot/alerts?state=open&per_page=100" \
  --jq '.[] | select(.security_advisory.severity != "low")
        | "\(.number) \(.dependency.package.name) \(.security_advisory.cve_id // .security_advisory.ghsa_id) fixed:\(.security_vulnerability.first_patched_version.identifier // "none")"'
gh pr list --author app/dependabot --state open
```

For each finding, list: the package, the CVE or GHSA, the installed version, the fixed version
(or "unfixed"), and whether it's a Python package (`requirements.txt`) or an OS package (Debian,
from the `python:3.13-slim` base). Show this table to the user before changing anything.

## 2. Branch

```bash
git checkout master && git pull -q origin master
git checkout -b deps/<package-or-cve>
```

`deps/` branches **don't bump** `__version__`.

## 3. Fix, in order of preference

1. **Dependabot PR**: if one exists for the package and changes only `requirements.txt`, ask
   the user, then merge it on its own with `gh pr merge <n> --merge`. That PR is the fix; don't
   also change the branch. Go to step 5 for the VERSIONS.md line, on a `deps/` branch from the
   updated master.
2. **Python package**: in `requirements.txt`, raise the `>=` floor (or the `==` pin) to the
   first patched version, or a later one in the same minor release. Raising a floor matters even
   though a rebuild already installs the newest version: it stops an older one ever coming back. Then check the package's changelog for breaking
   changes. A transitive dependency missing from `requirements.txt` gets an explicit pin, with a
   comment naming the CVE.
3. **OS package** (Debian): there is nothing to pin. Check whether a fresh build picks up the
   fixed package (step 4's Trivy scan). If Debian has no fix yet, Trivy's `--ignore-unfixed`
   already hides it, so it shouldn't be in the issue. Re-check before going on.
4. **`.trivyignore`** (last resort, and ask the user first): only when the vulnerable code isn't
   reachable in this app. Add the ID with a comment saying why, and a date to review it, as
   the file's header requires:

   ```text
   # <package>: <why it doesn't apply to Race Crew Network>. Review by YYYY-MM-DD.
   CVE-YYYY-NNNNN
   ```

## 4. Verify

```bash
.venv/bin/pip install -r requirements.txt
.venv/bin/pytest -q                                   # ask first
docker build -t rcn-security-check .
trivy image --severity HIGH,CRITICAL --ignore-unfixed --ignorefile .trivyignore rcn-security-check
```

- The Trivy scan must show no HIGH/CRITICAL findings for the packages you fixed.
- If a runtime library changed (Flask and its extensions, SQLAlchemy, Jinja2, Werkzeug,
  gunicorn, PyMySQL, and so on), ask and then run `/browser-test` as a smoke test.
- Delete the scan image afterwards: `docker image rm rcn-security-check`.

## 5. Record

Add one line under `## Unreleased` → `### Security` at the top of `VERSIONS.md`:

```markdown
- YYYY-MM-DD: bump <package> X → Y to fix CVE-YYYY-NNNNN (<scan issue #n / Dependabot #m>)
```

## 6. Ship and close

- Ship with `/release`. It takes the `deps/` path: no version bump and no tag, but the merge
  still deploys.
- The scan issue closes itself after the next clean nightly scan. To confirm sooner, ask, then
  run `gh workflow run vulnerability-scan.yml`, and once it's clean check that the issue closed.
  If the user wants it closed by hand, ask first, then run
  `gh issue close <n> --comment "Fixed in #<pr>"`.
