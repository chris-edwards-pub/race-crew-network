import json
import os

import click
from flask import Flask

from app import db
from app.models import User


def ensure_admin() -> None:
    """Create the initial admin from INIT_ADMIN_EMAIL/PASSWORD unless one exists."""
    admin_exists = User.query.filter_by(is_admin=True).first()
    if admin_exists:
        click.echo("Admin account already exists.")
        return

    email = os.environ.get("INIT_ADMIN_EMAIL")
    password = os.environ.get("INIT_ADMIN_PASSWORD")
    if not email or not password:
        raise SystemExit(
            "ERROR: INIT_ADMIN_EMAIL and INIT_ADMIN_PASSWORD must be set "
            "for first deploy. Add them to your environment or .env file."
        )

    user = User(
        email=email,
        display_name="Administrator",
        initials="AD",
        is_admin=True,
        is_skipper=True,
        avatar_seed=User.generate_avatar_seed(),
    )
    user.set_password(password)
    db.session.add(user)
    db.session.commit()
    click.echo(f"Admin account created for {email}.")


def register_commands(app: Flask) -> None:
    @app.cli.command("init-admin")
    def init_admin() -> None:
        """Initialize default admin account if none exists."""
        ensure_admin()

    @app.cli.command("prepare")
    def prepare() -> None:
        """Run migrations and create the admin if needed, in one process.

        Used by entrypoint.sh at container start. Each `flask` command pays the full
        app start-up cost (~15s on the Lightsail micro plan), so doing both here gets
        gunicorn listening sooner and helps the deploy pass Lightsail's health check.
        """
        from flask_migrate import upgrade

        click.echo("Running database migrations...")
        upgrade()
        click.echo("Initializing admin account if needed...")
        ensure_admin()

    @app.cli.command("create-admin")
    @click.option("--email", prompt=True)
    @click.option("--password", prompt=True, hide_input=True, confirmation_prompt=True)
    @click.option("--name", prompt="Display name")
    @click.option("--initials", prompt="Initials (2-3 chars)")
    def create_admin(email: str, password: str, name: str, initials: str) -> None:
        """Create an admin user account."""
        if User.query.filter_by(email=email).first():
            click.echo(f"Error: User with email {email} already exists.")
            raise SystemExit(1)

        user = User(
            email=email,
            display_name=name,
            initials=initials.upper(),
            is_admin=True,
            is_skipper=True,
            avatar_seed=User.generate_avatar_seed(),
        )
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        click.echo(f"Admin user '{name}' ({initials.upper()}) created successfully.")

    @app.cli.command("send-reminders")
    def send_reminders() -> None:
        """Send all scheduled reminder emails (digests, RSVP reminders, coming-up reminders)."""
        from app.notifications.service import send_all_reminders

        summary = send_all_reminders()
        click.echo(json.dumps(summary, indent=2))

    @app.cli.command("process-email-queue")
    def process_email_queue_cmd() -> None:
        """Process pending emails in the queue, respecting the hourly rate limit."""
        from app.notifications.rate_limits import process_email_queue

        result = process_email_queue()
        click.echo(json.dumps(result, indent=2))
