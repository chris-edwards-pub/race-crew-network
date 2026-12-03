---
name: browser-test
description: Smoke-test the locally running Race Crew Network app in the user's Chrome via Claude in Chrome (mcp__claude-in-chrome__* tools) before opening a PR — core flows, the branch's changed pages, responsive widths and console errors. Use when the user asks for browser testing, UI testing, or runs /browser-test.
---

# Browser test (Claude in Chrome)

Drive the local app in a new Chrome tab, check the core flows and whatever this branch
changed, and report pass/fail. This complements `pytest`; it never replaces the required
pytest tests.

Load the `claude-in-chrome` (or `anthropic-skills:chrome-browser`) skill first for how to use
the browser tools. If the tools are not available, tell the user to run `/chrome` (or restart
with `claude --chrome`) and grant the extension access to `localhost`, then stop.

## 1. Preflight

1. Find the running app, in this order:
   - `docker compose ps` shows `web` up → base URL `http://localhost`
   - `./dev.sh status` reports Flask running → base URL `http://localhost:${DEV_PORT:-5001}`
   - Neither → ask the user to start one (`docker compose up --build` or `./dev.sh start`) and stop.
2. Credentials: read `INIT_ADMIN_EMAIL` and `INIT_ADMIN_PASSWORD` from `.env` at runtime
   (e.g. `grep -E '^INIT_ADMIN_(EMAIL|PASSWORD)=' .env`). Never print the password in your
   output, never write it to any file, and type it only into the localhost login form.
3. Run `git diff --stat master...HEAD` and note changed templates (`app/templates/**`),
   routes (`app/**/routes*.py`, blueprints), and static JS/CSS. Map each to the page(s) it renders.
4. Record a run tag: `BROWSER-TEST <YYYYMMDD-HHMM>`.

## 2. Rules

- Open a **new tab**; do not use or close the user's other tabs.
- Only act on the local base URL. Do not follow links off localhost.
- Do **not** send real email: skip "Send test email", "Resend invites", notify-crew actions and
  invites with "send email" checked, unless the user confirms email is pointed at a sandbox.
- Do **not** trigger AI import / document discovery / URL import (calls Anthropic and external sites).
- Do **not** impersonate users, edit/delete existing users, or delete anything not created by this run.
- Stop and ask on unexpected confirm dialogs, payment/credential prompts, or anything destructive.
- After every page load and every action, read the console for errors and note any 4xx/5xx page.
  A `fetch()` status check does not run page JS — load each page in the tab before reading the console.
- Never click a control that raises a native `confirm()`/`alert()` (e.g. Delete buttons): it freezes
  the extension until the user dismisses it. Use the form's endpoint via `fetch` POST with the page's
  `csrf_token` instead (see row 10).

## 3. Core checklist (desktop, ~1280×800)

| # | Flow | Pass when |
|---|------|-----------|
| 1 | `/logout` (if logged in), then `/` logged out | Login page renders (with version in footer), no admin controls |
| 2 | `/login` with admin creds | Redirects to `/`, navbar shows logged-in user |
| 3 | `/` schedule | Regatta list renders; toggling RSVP Yes/Maybe/No filters updates the list |
| 4 | `/regattas/new` | Create regatta named with the run tag, future dates; it appears on `/` |
| 5 | Edit that regatta (`/regattas/<id>/edit`) | Change location; change shows on `/` |
| 6 | Own RSVP dropdown on that regatta | Set Yes → badge shows; set back to — |
| 7 | Crew "Set RSVP" modal (if admin has crew) | Yes/Maybe/No/Clear **disabled until a crew member is selected** (v0.77.2) |
| 8 | `/my-crew`, `/profile`, `/help`, `/calendar/subscribe` | Each renders, no errors |
| 9 | `/admin/users`, `/admin/email-stats`, `/admin/ai-stats`, `/admin/import` | Each renders (view only) |
| 10 | Cleanup: delete the run-tag regatta — `fetch('/regattas/<id>/delete', {method:'POST'})` with `csrf_token` from the page, after confirming the row's name is the run tag | Gone from `/` |
| 11 | `/logout` | Back to logged-out view |

Skip a row (and say so) if its preconditions aren't met, e.g. no crew for row 7.

## 4. Changed-pages pass

For each page mapped in preflight step 3, exercise the changed behaviour directly: submit the
changed forms, click new buttons, try the edge case the branch fixes (e.g. double-submit,
empty selection). This is the most important part of the run — spend most effort here.

## 5. Responsive pass

Check `/`, one regatta form, `/my-crew`, and every changed page at each width below.

Chrome won't shrink a window below ~600px, so `resize_window` can't reach phone widths. Keep the
window at desktop size and, for 375 and 768, inject a same-origin `<iframe>` of that exact
width/height (position:fixed, top-left, high z-index), load the page in it, and run the checks
against `iframe.contentWindow`/`contentDocument` (media queries follow the iframe width). Click the
iframe's `.navbar-toggler` to confirm the menu opens, screenshot, then remove the iframe.


- **Mobile** 375×812 — navbar collapses to toggler and opens; no horizontal scroll
  (`document.documentElement.scrollWidth <= window.innerWidth`); buttons tappable, text not clipped
- **Tablet** 768×1024 — layout adapts, tables/cards readable
- **Desktop** 1280×800 — full layout

Screenshot each changed page at each width; screenshot every failure.

## 6. Report

End with:

1. Summary line: base URL, branch, run tag, pass/fail counts.
2. Table: `Flow | Viewport | Result (PASS/FAIL/SKIP) | Notes / console errors`.
3. Failures: steps to reproduce, what was expected, what happened, screenshot.
4. Confirm the run-tag regatta was deleted (or list anything left behind).

Do not fix code during the run; report first and let the user decide.
