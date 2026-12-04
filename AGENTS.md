# Race Crew Network — Project Standards

## Python Standards
- Python 3.13
- Type hints encouraged on function signatures
- f-strings over `.format()` or `%` formatting
- Use pathlib for file paths where practical
- The local dev enviroment uses .venv

## Code Style
- **Formatter:** Black (line length 88)
- **Imports:** isort (Black-compatible profile)
- **Linting:** flake8 (max line length 120, configured in `.flake8`)
- Run: `black . && isort . && flake8`

## Project Conventions
- Flask app factory pattern (`create_app()` in `app/__init__.py`)
- Blueprints for route organization (`auth`, `regattas`)
- SQLAlchemy models in `app/models.py`
- Config from environment variables via `app/config.py`
- All secrets in `.env` — **never committed**

## Claude Code skills (`.claude/skills/`)
- `/release` — ship a branch: version bump, `VERSIONS.md`, checks, commit → PR → merge → tag → cleanup
- `/browser-test` — required Claude in Chrome test of the local Docker build
- `/verify-deploy` — after a tag, confirm production serves the new version
- `/new-migration` — write and verify a schema migration
- `/security-fix` — resolve an open `security/vulnerability-scan` issue or Dependabot alert

## Version Schema
Semantic Versioning (SemVer): `MAJOR.MINOR.PATCH`, tracked in `app/__init__.py` as `__version__`
- **MAJOR:** breaking changes (auth overhaul, DB schema rewrite)
- **MINOR:** new features (new page, new functionality)
- **PATCH:** bug fixes, small tweaks
- **Every `feature/` or `fix/` branch must bump the version and update `VERSIONS.md` before merging**: `feature/` bumps MINOR, `fix/` bumps PATCH
- `deps/` branches **do not bump the version**; they add a line under `## Unreleased` → `### Security`
- Every merge to `master` from `feature/`/`fix/` is tagged `v<version>`, then verified with `/verify-deploy`
- Nightly security rebuilds are automated (`vulnerability-scan.yml`, see README "Nightly security scan"); humans only act on the `security/vulnerability-scan` issue, with `/security-fix`
- A weekly `claude-model-check.yml` opens an `ai/model-check` issue if `CLAUDE_MODEL` is unavailable, deprecated or retired; fix it on a `fix/` branch

## Task Tracking
- When working on complex or multi-step tasks, create a todo list to track progress and remain on track
- Check off items as they are completed to maintain visibility into what remains

## Git Workflow
- `master` branch is production-ready — **never push directly to master**
- All work must be on a branch: `feature/<name>` for new work, `fix/<name>` for bug fixes, `deps/<name>` for security/dependency-only changes
- Merge to `master` via PR when complete and tested
- Commit messages: imperative mood, concise ("Add regatta CRUD routes")
- Outside a release, don't commit, push, open/merge PRs, tag or delete branches on your own. When the user says to ship/release (or runs `/release`), do the whole release end to end **without asking at each step**: branch (if still on `master`), tests, commit, push, PR, merge, tag, cleanup, `/verify-deploy`. Stop and report only on a failure
- "Tests pass" means `pytest` **and**, when the branch changes app code, templates, routes or static files, `/browser-test` against the local Docker container. Don't ship until both pass. Skip `/browser-test` when the branch changes none of those (scripts, workflows, tests, docs, skills)

## Testing
- Framework: pytest, tests in `tests/`. Run: `pytest` (or `.venv/bin/pytest` outside venv)
- **Fixtures** (`tests/conftest.py`):
  - `app` — Flask app with SQLite in-memory DB, CSRF disabled, `TESTING=True`
  - `db` — SQLAlchemy database instance
  - `client` — Flask test client
  - `admin_user` — pre-created admin user (admin@test.com / password)
  - `logged_in_client` — test client already authenticated as admin
- **Patterns**: use `unittest.mock.patch` for external APIs (Anthropic, requests); all fixtures are function-scoped
- **All new features and bug fixes MUST include tests** — write and run tests for every code change before considering it complete
- Run tests (`pytest`, and `/browser-test` when required) without asking
- **Run tests in the `test-runner` subagent** (`.claude/agents/test-runner.md`, Sonnet, low effort): use the Agent tool with `subagent_type: "test-runner"` for `pytest`; `/browser-test` forks into it automatically. Fix failures in the main session, then rerun through the subagent
- **Review code in the `code-reviewer` subagent** (`.claude/agents/code-reviewer.md`, Sonnet, low effort, read-only) before shipping: `/release` runs it on the branch diff; fix `important` findings in the main session
- **Run the full test suite (`pytest`) after every change** to ensure nothing is broken
- **Browser testing (required):** before any commit/PR that changes app code, templates, routes or static JS/CSS, run `/browser-test` against the Docker containers (`docker compose up --build`, http://localhost). It complements pytest; it doesn't replace it. `./dev.sh` is not a substitute unless the user asks
- Local admin credentials are set via `INIT_ADMIN_EMAIL` and `INIT_ADMIN_PASSWORD` in `.env`

## Docker
- Local: `docker compose up --build` — `web` (Flask/Gunicorn, http://localhost) and `db` (MySQL 8); Docker and MySQL are installed locally
- Production: AWS Lightsail container service (HTTPS terminated by Lightsail)

## Database
- Every feature or code change that depends on a schema update must have a corresponding migration applied first; write it with `/new-migration`

## Security
- This is a public repo, store all sensitive information in GitHub secrets and variables
- Check each PR for known security issues
- When planning take security into consideration

## Design
- All pages and components must be responsive — designed to work on phones, tablets, and desktop screens
- Use Bootstrap's responsive grid, breakpoints, and utility classes to ensure layouts adapt to all screen sizes
- Test views at mobile (< 576px), tablet (768px), and desktop (1200px+) widths

## Documentation
- Keep the README.md file up to date with each PR
