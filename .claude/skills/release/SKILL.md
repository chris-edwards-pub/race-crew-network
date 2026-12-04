---
name: release
description: Ship the current feature/, fix/ or deps/ branch the Race Crew Network way — version bump, VERSIONS.md (incl. the Unreleased/Security convention), README check, lint, pytest, /browser-test gate, then commit → push → PR → merge → tag → branch cleanup → /verify-deploy, confirming with the user at every step. Use when the user says to ship/release/merge the branch or "commit, push, merge etc.", or runs /release.
---

# Release a branch

Takes a finished branch to production. **Ask the user before each numbered step in section 4,
and before running pytest or `/browser-test`.** One approval covers only the step it was given for.

## 1. Preflight

```bash
BRANCH=$(git branch --show-current)
git status --short
git diff --stat master...HEAD
```

- On `master`: stop. Work must be on `feature/<name>`, `fix/<name>` or `deps/<name>`.
- Any other prefix: ask which kind of release it is.
- Note whether the diff touches app code (`app/**/*.py`), templates (`app/templates/**`),
  routes, or static files (`app/static/**`). This decides whether `/browser-test` is required.

## 2. Version and changelog

```bash
MASTER_V=$(git show master:app/__init__.py | grep -oE '__version__ = "[^"]+"' | cut -d'"' -f2)
BRANCH_V=$(grep -oE '__version__ = "[^"]+"' app/__init__.py | cut -d'"' -f2)
```

| Branch | `__version__` | VERSIONS.md |
| --- | --- | --- |
| `feature/` | bump MINOR, reset PATCH (0.79.2 → 0.80.0) | release section |
| `fix/` | bump PATCH (0.79.2 → 0.79.3) | release section |
| `deps/` | **no bump** | one line under `## Unreleased` → `### Security` |

If `BRANCH_V` is already newer than `MASTER_V` the bump is done; check it is the right kind.

**Release section** (`feature/`, `fix/`). The top of `VERSIONS.md` always starts with
`## Unreleased` / `### Security`. Rewrite it as:

```markdown
## Unreleased

### Security

## X.Y.Z
- User-facing bullet: what changed and why it matters (one per change)

### Security
- <any lines that were under Unreleased → Security, moved here unchanged>
```

Leave out the release's `### Security` subsection if Unreleased had no security lines.

**deps line**: `- YYYY-MM-DD: <what changed> (<package>, <CVE or Dependabot #>)`.

## 3. Checks

1. README: if the branch adds or changes a user-visible feature, command, setting or workflow,
   confirm README.md was updated (AGENTS.md: keep README up to date with each PR).
2. Lint only the changed Python files. 11 files already fail Black on `master`, so don't
   reformat files the branch didn't touch:

   ```bash
   FILES=$(git diff --name-only master...HEAD -- '*.py'; git diff --name-only -- '*.py')
   .venv/bin/black --check $FILES && .venv/bin/isort --profile black --check-only $FILES \
     && .venv/bin/flake8 $FILES
   ```

3. Ask, then run `.venv/bin/pytest -q`. Every change needs tests; if the branch adds behaviour
   without tests, say so before going on.
4. If section 1 found app code, template, route or static changes: ask, then run
   `/browser-test`. Continue only when it passes, or the user explicitly waives it.

## 4. Ship (confirm each step)

Run each step as its **own** command. Chaining commit, push and PR in one shell call gets
blocked by the auto-mode classifier.

1. **Commit.** Stage the specific files (never `.env`, `.claude/settings.local.json` or secrets).
   Imperative, concise subject, with the version in parentheses for `feature/`/`fix/`, e.g.
   `Fix navbar overflowing on tablet widths (v0.79.2)`. End with the attribution line from the
   session's instructions. Pass the message with a heredoc.
2. **Push.** `git push -u origin "$BRANCH"`.
3. **PR.** Write the body (Summary, Test plan with pytest / browser-test results, attribution
   line) to a file in the scratchpad, then
   `gh pr create --base master --title "<subject>" --body-file <file>`.
4. **Merge.** `gh pr merge <n> --merge --delete-branch`. A merge commit, never squash: the tag
   goes on the merge commit.
5. **Update master.** `git checkout master && git pull -q origin master`.
6. **Tag** (`feature/`/`fix/` only). Confirm `__version__` on master is the new version, then
   `git tag v<version> && git push origin v<version>`.
7. **Clean up.** `git branch -d "$BRANCH"` (it may already be gone), then `git fetch --prune`.

## 5. Verify

- `feature/`/`fix/`: run `/verify-deploy`.
- `deps/`: the merge deploys (changing `requirements.txt` triggers the deploy), but there is no
  new version to match. Watch the run as in `/verify-deploy` step 2 and confirm `/version` still
  reports the current version.
- A commit that only changes `VERSIONS.md` doesn't deploy (`paths-ignore`). Say so and stop.

## 6. Report

A short summary: the version, the PR link, the merge commit, the tag, and the deploy result
from `/verify-deploy`. Mention anything skipped or waived.
