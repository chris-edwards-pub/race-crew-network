---
name: new-migration
description: Write an Alembic (Flask-Migrate) schema migration for Race Crew Network in the repo's hand-written style — next sequential revision ID, upgrade/downgrade, MySQL 8–safe DDL — verify upgrade → downgrade → upgrade against the local Docker MySQL, and add a model test. Use whenever app/models.py changes a table/column/index, or the user asks for a migration, or runs /new-migration.
---

# New migration

AGENTS.md: every change that depends on a schema update needs a migration. Production runs
MySQL 8, and `entrypoint.sh` runs `flask db upgrade` on every container start, so a broken
migration takes the site down on deploy. Tests use SQLite `create_all` and **never run
migrations**, so the Docker MySQL check in step 5 is the migration's only test.

## 1. Find the current head

```bash
grep -H '^down_revision\|^revision' migrations/versions/*.py
```

The head is the `revision` that no other file names as its `down_revision`. If there are two
heads (two branches each added one), stop and tell the user: they need a merge migration or
a rebase first.

## 2. Pick the revision ID and filename

Recent migrations use hand-made sequential IDs: one letter plus a sliding hex run, each
one step on from the last:

```text
n4d5e6f7a8b9 → o5e6f7a8b9c0 → p6f7a8b9c0d1 → q7a8b9c0d1e2 → r8b9c0d1e2f3 …
```

The next ID takes the next letter, increments the digit (mod 10), and shifts the 10 hex
characters one place. Check it's unique with `ls migrations/versions | grep <id>`. Name the
file `migrations/versions/<id>_<snake_case_description>.py`, e.g. `q7a8b9c0d1e2_add_boat_name_to_users.py`.

## 3. Write the file

Match `p6f7a8b9c0d1_add_invite_sent_at_to_users.py`:

```python
"""Add boat_name to users

Revision ID: q7a8b9c0d1e2
Revises: p6f7a8b9c0d1
Create Date: YYYY-MM-DD
"""

import sqlalchemy as sa
from alembic import op

revision = "q7a8b9c0d1e2"
down_revision = "p6f7a8b9c0d1"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("boat_name", sa.String(100), nullable=True))


def downgrade():
    op.drop_column("users", "boat_name")
```

Rules:

- Copy the column types, lengths and nullability from `app/models.py` exactly.
- **NOT NULL column on an existing table**: give it a `server_default` (for example
  `sa.text("1")`, as in `o5e6f7a8b9c0`), or add it nullable, backfill with `op.execute`,
  then `op.alter_column(..., nullable=False, existing_type=...)`. MySQL needs `existing_type` on
  `alter_column`.
- Name indexes, unique constraints and foreign keys explicitly (`op.create_index("ix_users_x", ...)`)
  so `downgrade()` can drop them by name.
- `downgrade()` must exactly undo `upgrade()`, in reverse order. For a data backfill, reverse
  it where possible, as `h8d9e0f1a2b3_backfill_avatar_seed.py` does.
- Plain `op.add_column` / `op.drop_column` is the default. `op.batch_alter_table` (used in a few
  older files) works too, but isn't needed: migrations only run on MySQL.
- Don't import app models in a migration. Use `sa.table()`/`sa.column()` for data changes.

## 4. Model and test

- Make the matching change in `app/models.py`, and in any form, route or template that uses it.
- Add or extend a test in `tests/test_models.py` (or the feature's test file) that covers the
  new field's default and behaviour, using the `app` / `db` fixtures.

## 5. Verify against local Docker MySQL (ask first)

This never touches production. Ask the user, then:

```bash
docker compose up --build -d
docker compose logs web | grep -iE "migration|error" | tail -20   # entrypoint ran upgrade
docker compose exec web flask db current                            # shows the new <id> (head)
docker compose exec web flask db downgrade -1
docker compose exec web flask db upgrade
docker compose exec web flask db current
```

All four must succeed, and `current` must end on the new ID. If `web` fails with
`Access denied`, use the `DATABASE_URL` compose override described in `/browser-test` preflight.
If downgrade fails, fix `downgrade()`; don't skip it.

Then ask, and run `.venv/bin/pytest -q`.

## 6. Hand off

- Add a VERSIONS.md bullet that mentions the schema change (e.g. "adds `users.boat_name`").
- The migration ships in the same PR as the code that needs it. On deploy, the entrypoint applies
  it before gunicorn starts.
- Continue with `/release` when the feature is done.
