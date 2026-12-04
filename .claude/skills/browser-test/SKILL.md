---
name: browser-test
description: Build and run the app in the local Docker containers and smoke-test it in the user's Chrome via Claude in Chrome (mcp__claude-in-chrome__* tools) before a PR — core flows, the branch's changed pages, /version, responsive widths and console errors. Use when the user asks for browser testing, UI testing, or runs /browser-test. Required before commit/PR whenever app code, templates, routes or static files changed.
---

# Browser test (Claude in Chrome, local Docker)

Build the current working tree into the local Docker containers, drive it in a new Chrome tab,
check the core flows and whatever this branch changed, and report pass/fail. This complements
`pytest` and never replaces it. Both must pass before the commit/PR prompt (see CLAUDE.md).

Load the `claude-in-chrome` (or `anthropic-skills:chrome-browser`) skill first for how to use
the browser tools. If the tools are not available, tell the user to run `/chrome` (or restart
with `claude --chrome`) and grant the extension access to `localhost`, then stop.

## 1. Preflight: build and start the containers

The default target is the **Docker container** (`http://localhost`), because it's the same
image and gunicorn/MySQL setup that production runs. Use `./dev.sh` (`http://localhost:5001`)
only if the user asks for it.

1. Stop the dev server if it's running (`./dev.sh status` / `./dev.sh stop`) so you can't test the
   wrong app.
2. `docker compose up --build -d` (run with a long timeout; the first build takes a few minutes).
3. Wait until `curl -s http://localhost/version` returns the working tree's version
   (`grep -oE '__version__ = "[^"]+"' app/__init__.py`). A match proves the container was rebuilt
   from the current code. A stale version means the build didn't pick up the changes; stop and say so.
4. If `web` keeps restarting, read `docker compose logs web | tail -30`:
   - `Access denied for user ...` → the password in `.env` `DATABASE_URL` doesn't match
     `MYSQL_PASSWORD` that the MySQL volume was initialised with. Don't edit `.env`. Write a
     compose override in the scratchpad that interpolates from `.env`, so no secret is written:

     ```yaml
     services:
       web:
         environment:
           DATABASE_URL: "mysql+pymysql://${MYSQL_USER}:${MYSQL_PASSWORD}@db:3306/${MYSQL_DATABASE}"
     ```

     Then run `docker compose -f docker-compose.yml -f <override> up -d web`, and tell the user
     to fix `.env`.
   - Anything else → report the error and stop.
5. Credentials: read `INIT_ADMIN_EMAIL` and `INIT_ADMIN_PASSWORD` from `.env` at runtime. The
   entrypoint runs `flask init-admin`, so the admin exists even on a fresh volume. Never write the
   password to a file, and type it only into the localhost login form.
6. Run `git diff --stat master...HEAD` plus `git status --short`, and note changed templates
   (`app/templates/**`), routes (`app/**/routes*.py`, `app/__init__.py`), and static JS/CSS.
   Map each to the page(s) or endpoint(s) it serves.
7. Record a run tag: `BROWSER-TEST <YYYYMMDD-HHMM>`. Everything this run creates uses it (or an
   `@example.test` email), and everything it creates is deleted at the end.

## 2. Rules

- Open a **new tab**; do not use or close the user's other tabs.
- Only act on the local base URL. Do not follow links off localhost.
- Do **not** send real email: skip "Send test email", "Resend invites", notify-crew actions and
  any invite with `send_email_invite` checked, unless the user confirms email goes to a sandbox.
- Do **not** trigger AI import / document discovery / URL import (calls Anthropic and external sites).
- Do **not** impersonate users or edit/delete pre-existing users or data. Only delete what this
  run created, and verify its name/email matches the run tag before deleting.
- Never click a control that raises a native `confirm()`/`alert()` (e.g. Delete buttons): it freezes
  the extension until the user dismisses it. POST to the form's endpoint with `fetch` and the page's
  `csrf_token` instead. Close Bootstrap modals with Escape.
- After every page load and action, read the console for errors and note any 4xx/5xx.
  A `fetch()` status check does not run page JS, so load each page in the tab before reading the console.
- Stop and ask on unexpected dialogs, credential prompts, or anything destructive.

## 3. Core checklist (desktop, 1280×800)

| # | Flow | Pass when |
| --- | --- | --- |
| 0 | `GET /version` | JSON `{"version": "<working-tree version>"}`, `Cache-Control: no-store` |
| 1 | `/logout`, then `/` logged out | Login page; footer `Race Crew Network v<version>`; no admin controls |
| 2 | Log in with admin creds | Redirects to `/`, admin menu visible |
| 3 | `/` schedule filters | Toggling RSVP Yes/Maybe/No changes the list (skip if the DB has no regattas) |
| 4 | `/regattas/new` | Create the run-tag regatta with future dates; it appears under Upcoming |
| 5 | Edit it (`/regattas/<id>/edit`) | Changed location shows on `/` |
| 6 | Own RSVP dropdown | Yes → ✓ badge; back to — → badge gone |
| 7 | Crew "Set RSVP" modal (`+` badge) | Yes/Maybe/No/Clear **disabled until a crew member is selected**, enabled after; close with Escape, no save |
| 8 | `/my-crew`, `/profile`, `/help`, `/calendar/subscribe` | Each loads in the tab, 200, no console errors |
| 9 | `/admin/users`, `/admin/email-stats`, `/admin/ai-stats`, `/admin/import` | Each loads in the tab, 200 (view only) |
| 10 | Cleanup | Run-tag regatta deleted (`POST /regattas/<id>/delete`); any test crew deleted (`POST /admin/users/<id>/delete`) |
| 11 | `/logout` | Back to login page |

**No crew on a fresh DB (row 7):** create one on `/my-crew` with name `BT Crew`, initials `BT`,
email `bt-crew-<runtag-digits>@example.test`, and **no** `send_email_invite`. It shows only the
invite link and sends no email. Removing from My Crew only unlinks, so delete the user in cleanup via
`/admin/users/<id>/delete` after confirming `/admin/users/<id>/edit` shows that email.

## 4. Changed-pages pass

For each page or endpoint mapped in preflight step 6, exercise the changed behaviour directly:
submit the changed forms, click new buttons, try the edge case the branch fixes (double-submit,
empty selection, wrong method → 405, etc.). This is the most important part of the run, so spend
most of the effort here.

## 5. Responsive pass

Check `/`, one regatta form, `/my-crew`, and every changed page, **logged in as admin** (the
admin menu makes the navbar widest).

Chrome won't shrink a window below ~600px. Keep the window at 1280 and inject a same-origin
`<iframe>` with **`border:0`** (a border shrinks the viewport and hides breakpoint bugs) at
`position:fixed; top:0; left:0; z-index:99999`. Check against `iframe.contentWindow` /
`contentDocument`, then remove it.

- **Phone 375×812**: `.navbar-toggler` visible, clicking it opens `.navbar-collapse.show`; no
  horizontal scroll (`documentElement.scrollWidth <= innerWidth`).
- **Tablet 768×1024 and 1024×768**: no horizontal scroll; tables/cards readable.
- **Breakpoint sweep**: resize the iframe from 760 to 1200 in 20px steps on `/` and record any
  width where `scrollWidth > innerWidth`. On overflow, list the elements whose right edge is
  past `innerWidth`.
- **Desktop 1280**: full navbar, no horizontal scroll.

Screenshot each changed page at each width and every failure (`zoom` with `save_to_disk`).

## 6. Report

1. Summary: base URL, image/version from `/version`, branch, run tag, pass/fail/skip counts.
2. Table: `Flow | Viewport | Result (PASS/FAIL/SKIP) | Notes / console errors`.
3. Failures: steps to reproduce, expected vs actual, affected width range, screenshot path, and
   whether it is new on this branch or pre-existing (check `master` if unsure).
4. Cleanup: confirm the run-tag regatta and any test users are gone, or list what's left.
5. Containers stay running; say so (`docker compose down` stops them).

Do not fix code during the run; report first and let the user decide.
