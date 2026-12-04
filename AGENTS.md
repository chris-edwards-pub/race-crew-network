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

## Version Schema
Semantic Versioning (SemVer): `MAJOR.MINOR.PATCH`
- **MAJOR:** breaking changes (auth overhaul, DB schema rewrite)
- **MINOR:** new features (new page, new functionality)
- **PATCH:** bug fixes, small tweaks
- Version tracked in `app/__init__.py` as `__version__`
- **Every `feature/` or `fix/` branch must bump the version and update `VERSIONS.md` before merging**
  - `feature/` branches bump MINOR (e.g. 0.13.0 → 0.14.0)
  - `fix/` branches bump PATCH (e.g. 0.14.0 → 0.14.1)
- **After merging, tag the merge commit:** `git tag v<version>` and `git push origin --tags`
- **Then verify the deploy:** run `/verify-deploy` (`.claude/skills/verify-deploy/SKILL.md`) to watch the "Deploy to Lightsail" run and confirm `https://www.racecrew.net/version` (and the page footer) show the new version

### Security maintenance (automated, no release)
- `vulnerability-scan.yml` runs nightly (06:00 UTC): Trivy scans the deployed `:latest` image and open HIGH/CRITICAL Dependabot alerts are fetched
  - Nothing found → done
  - Found → rebuild as `:<version>-<YYYYMMDD>`, rescan, run `pytest` inside the rebuilt image
  - Clean and tests pass → deploy and verify, move `:latest`, and a bot PR adds a line under `## Unreleased` → `### Security` in `VERSIONS.md`
  - Still vulnerable or tests fail → a GitHub issue (label `security/vulnerability-scan`) is opened/updated and nothing is deployed
- Humans only act on that issue: fix on a `deps/<name>` branch (e.g. bump an `==` pin, merge a Dependabot security PR, or add a `.trivyignore` entry with justification). `deps/` branches **do not bump the version**; add a one-line entry under `## Unreleased` → `### Security`
- The next `feature/` or `fix/` release renames `## Unreleased` to its version and adds a fresh empty `## Unreleased` / `### Security` section on top
- Image tags: `:<version>` = frozen release (pushed only on the first build of a version, never pruned — use it for rollback); `:<version>-<YYYYMMDD>` = nightly security rebuild; `:latest` = currently deployed; `:<sha>` = push build

## Task Tracking
- When working on complex or multi-step tasks, create a todo list to track progress and remain on track
- Check off items as they are completed to maintain visibility into what remains

## Git Workflow
- `master` branch is production-ready — **never push directly to master**
- All work must be on a branch: `feature/<name>` for new work, `fix/<name>` for bug fixes, `deps/<name>` for security/dependency-only changes (no version bump)
- Merge to `master` via PR when complete and tested
- Commit messages: imperative mood, concise ("Add regatta CRUD routes")
- **After tests pass**, prompt the user to: commit, push, create PR, merge, tag, and clean up branches — do not proceed without confirmation at each step
  - "Tests pass" means `pytest` **and**, when the branch changes app code, templates, routes or static files, `/browser-test` against the local Docker container. Do not offer to commit/PR until both have passed (or the user explicitly waives the browser test)

## Testing
- Framework: pytest
- Tests in `tests/` directory
- Run: `pytest` (or `.venv/bin/pytest` outside venv)
- **Fixtures** (`tests/conftest.py`):
  - `app` — Flask app with SQLite in-memory DB, CSRF disabled, `TESTING=True`
  - `db` — SQLAlchemy database instance
  - `client` — Flask test client
  - `admin_user` — pre-created admin user (admin@test.com / password)
  - `logged_in_client` — test client already authenticated as admin
- **Test files**:
  - `test_app_factory.py` — app creation, config, blueprints, version
  - `test_models.py` — User, Regatta, Document, RSVP models and cascades
  - `test_admin_routes.py` — access control, import preview/confirm, document review
  - `test_admin_helpers.py` — helper functions (_is_private_ip, _parse_clubspot_regatta_id, etc.)
  - `test_ai_service.py` — AI extraction/discovery with mocked Anthropic API
- **Patterns**: use `unittest.mock.patch` for external APIs (Anthropic, requests); all fixtures are function-scoped
- **All new features and bug fixes MUST include tests** — write and run tests for every code change before considering it complete
- **Always ask the user before running tests** — never run `pytest` without prompting first
- **Run the full test suite (`pytest`) after every change** to ensure nothing is broken
- **Browser testing (required):** before any commit/PR that changes app code, templates, routes, or static JS/CSS, run `/browser-test` (`.claude/skills/browser-test/SKILL.md`). It builds the working tree with `docker compose up --build`, confirms `http://localhost/version` matches `__version__`, then Claude in Chrome checks core flows, the branch's changed pages, responsive widths (including the 768–1200px breakpoint sweep), and console errors. Ask the user before running it, same as pytest. It complements pytest; it does not replace required tests. `./dev.sh` is not a substitute unless the user asks

## Docker
- Local dev: `docker compose up --build`
- Production: AWS Lightsail container service
- 3 containers: web (Flask/Gunicorn), db (MySQL 8), nginx (reverse proxy)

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

## Local testing
- Testing can be done locally.  Docker and Mysql are both locally installed.
- Testing should be done with each PR: `pytest` plus `/browser-test` against the Docker containers (`docker compose up --build`, http://localhost)
- Local admin credentials are set via `INIT_ADMIN_EMAIL` and `INIT_ADMIN_PASSWORD` in `.env`

## Database
- Every feature or code change that depends on a schema update must have a corresponding migration applied first.