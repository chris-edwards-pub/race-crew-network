import logging
import os
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from flask import (current_app, flash, redirect, render_template, request,
                   session, url_for)
from flask_login import current_user, login_required, login_user, logout_user
from sqlalchemy import func
from werkzeug.exceptions import RequestEntityTooLarge
from werkzeug.utils import secure_filename

from app import db, storage
from app.admin.email_service import (_send_via_ses, is_email_configured,
                                     send_email)
from app.auth import bp
from app.models import RSVP, Document, Regatta, User, skipper_crew
from app.security import is_safe_redirect_target

logger = logging.getLogger(__name__)

ALLOWED_PROFILE_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp"}


def _validate_password_strength(password: str) -> str | None:
    """Return error message if password is weak, or None if OK."""
    if len(password) < 8:
        return "Password must be at least 8 characters."
    if not any(c.isupper() for c in password):
        return "Password must contain at least one uppercase letter."
    if not any(c.islower() for c in password):
        return "Password must contain at least one lowercase letter."
    if not any(c.isdigit() for c in password):
        return "Password must contain at least one number."
    return None


def _profile_image_limit_bytes() -> int:
    return int(
        current_app.config.get(
            "PROFILE_IMAGE_MAX_BYTES",
            current_app.config.get("MAX_CONTENT_LENGTH", 10 * 1024 * 1024),
        )
    )


def _profile_image_limit_mb() -> int:
    return _profile_image_limit_bytes() // (1024 * 1024)


def _build_profile_image_url(image_key: str | None) -> str | None:
    """Return a temporary URL for a stored profile image key."""
    if not image_key:
        return None

    try:
        return storage.get_file_url(image_key)
    except Exception:
        logger.exception("Failed to generate profile image URL for key: %s", image_key)
        return None


def _upload_profile_image(file_storage) -> str:
    """Validate and upload a profile image, returning its storage key."""
    safe_name = secure_filename(file_storage.filename or "")
    ext = os.path.splitext(safe_name)[1].lower()
    if ext not in ALLOWED_PROFILE_IMAGE_EXTENSIONS:
        raise ValueError("Profile picture must be a JPG, JPEG, PNG, GIF, or WEBP file.")

    file_storage.stream.seek(0, os.SEEK_END)
    file_size = file_storage.stream.tell()
    file_storage.stream.seek(0)
    if file_size > _profile_image_limit_bytes():
        raise ValueError(
            f"Profile picture must be {_profile_image_limit_mb()} MB or smaller."
        )

    stored_filename = f"profile-images/{uuid.uuid4().hex}{ext}"
    storage.upload_file(file_storage, stored_filename)
    return stored_filename


def _send_invite_email(email: str, invite_url: str, inviter_name: str) -> None:
    """Send a welcome email with the invite link."""
    subject = "You're invited to Race Crew Network"
    body_text = (
        f"You've been invited to join {inviter_name}'s crew on Race Crew Network!\n\n"
        f"Click the link below to set up your account:\n{invite_url}\n\n"
        "See you on the water!"
    )
    body_html = (
        "<h2>You're invited to Race Crew Network!</h2>"
        f"<p>You've been invited to join {inviter_name}'s crew. "
        "Click the link below to set up your account:</p>"
        f'<p><a href="{invite_url}">Accept Invitation</a></p>'
        "<p>See you on the water!</p>"
    )
    send_email(email, subject, body_text, body_html)


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("regattas.index"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = User.query.filter_by(email=email).first()

        if user and user.invite_token is None and user.check_password(password):
            login_user(user)
            next_page = request.args.get("next")
            if not is_safe_redirect_target(next_page):
                next_page = None
            return redirect(next_page or url_for("regattas.index"))

        flash("Invalid email or password.", "error")

    return render_template("login.html")


def _send_reset_email(email: str, reset_url: str) -> None:
    """Send a password reset email via SES (bypasses opt-in and rate limits)."""
    subject = "Reset your Race Crew Network password"
    body_text = (
        "We received a request to reset your password.\n\n"
        f"Click the link below to set a new password:\n{reset_url}\n\n"
        "This link will expire in 1 hour.\n\n"
        "If you didn't request this, you can safely ignore this email."
    )
    body_html = (
        "<h2>Password Reset</h2>"
        "<p>We received a request to reset your password. "
        "Click the link below to set a new password:</p>"
        f'<p><a href="{reset_url}">Reset Password</a></p>'
        "<p>This link will expire in 1 hour.</p>"
        "<p>If you didn't request this, you can safely ignore this email.</p>"
    )
    _send_via_ses(email, subject, body_text, body_html)


@bp.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    if current_user.is_authenticated:
        return redirect(url_for("regattas.index"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        user = User.query.filter_by(email=email).first()

        # Only send reset for registered users (no invite_token)
        if user and user.invite_token is None:
            token = secrets.token_urlsafe(32)
            user.reset_token = token
            user.reset_token_expires_at = datetime.now(timezone.utc) + timedelta(
                hours=1
            )
            db.session.commit()

            reset_url = url_for("auth.reset_password", token=token, _external=True)
            try:
                _send_reset_email(email, reset_url)
            except Exception:
                logger.exception("Failed to send password reset email to %s", email)

        # Always show generic message to prevent email enumeration
        flash(
            "If an account with that email exists, we've sent a password reset link.",
            "info",
        )
        return redirect(url_for("auth.forgot_password"))

    return render_template("forgot_password.html")


@bp.route("/reset-password/<token>", methods=["GET", "POST"])
def reset_password(token: str):
    user = User.query.filter_by(reset_token=token).first_or_404()

    expires = user.reset_token_expires_at.replace(tzinfo=timezone.utc)
    if expires < datetime.now(timezone.utc):
        flash("This reset link has expired. Please request a new one.", "error")
        return redirect(url_for("auth.forgot_password"))

    if request.method == "POST":
        password = request.form.get("password", "")
        password2 = request.form.get("password2", "")

        strength_error = _validate_password_strength(password)
        if strength_error:
            flash(strength_error, "error")
        elif password != password2:
            flash("Passwords do not match.", "error")
        else:
            user.set_password(password)
            user.reset_token = None
            user.reset_token_expires_at = None
            db.session.commit()
            flash("Your password has been reset. Please log in.", "success")
            return redirect(url_for("auth.login"))

    return render_template("reset_password.html", token=token)


@bp.route("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("auth.login"))


@bp.route("/register/<token>", methods=["GET", "POST"])
def register(token: str):
    user = User.query.filter_by(invite_token=token).first()
    if user is None:
        # Token is cleared on registration, so this is usually a double-tapped
        # submit or a reused invite link — don't show a bare 404
        if current_user.is_authenticated:
            return redirect(url_for("regattas.index"))
        flash(
            "This invite link has already been used or is no longer valid. "
            "Please log in.",
            "info",
        )
        return redirect(url_for("auth.login"))

    if request.method == "POST":
        display_name = request.form.get("display_name", "").strip()
        initials = request.form.get("initials", "").strip().upper()
        password = request.form.get("password", "")
        password2 = request.form.get("password2", "")

        if not display_name or not initials:
            flash("Name and initials are required.", "error")
        elif len(initials) < 2 or len(initials) > 3 or not initials.isalnum():
            flash("Initials must be 2-3 letters or numbers.", "error")
        elif _validate_password_strength(password):
            flash(_validate_password_strength(password), "error")
        elif password != password2:
            flash("Passwords do not match.", "error")
        else:
            user.display_name = display_name
            user.initials = initials
            user.set_password(password)
            user.invite_token = None  # Mark registration complete
            if not user.avatar_seed:
                user.avatar_seed = User.generate_avatar_seed()

            # Auto-link to inviting skipper's crew
            inviter = None
            if user.invited_by:
                inviter = db.session.get(User, user.invited_by)
                if inviter and inviter.is_skipper:
                    if user not in inviter.crew_members.all():
                        inviter.crew_members.append(user)

            db.session.commit()

            # Notify the skipper that crew member joined
            if inviter and inviter.is_skipper:
                try:
                    from app.notifications.service import notify_crew_joined

                    notify_crew_joined(user, inviter)
                except Exception:
                    logger.exception(
                        "Failed to send crew-joined notification for user %s",
                        user.id,
                    )

            login_user(user)
            flash("Welcome aboard!", "success")
            return redirect(url_for("regattas.index"))

    return render_template("register.html", user=user)


@bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    if request.method == "POST":
        display_name = request.form.get("display_name", "").strip()
        initials = request.form.get("initials", "").strip().upper()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        password2 = request.form.get("password2", "")
        remove_profile_image = request.form.get("remove_profile_image") == "on"
        profile_image = request.files.get("profile_image")

        if not display_name or not initials or not email:
            flash("Name, initials, and email are required.", "error")
        elif len(initials) < 2 or len(initials) > 3 or not initials.isalnum():
            flash("Initials must be 2-3 letters or numbers.", "error")
        elif email != current_user.email and User.query.filter_by(email=email).first():
            flash("That email is already in use.", "error")
        elif password and _validate_password_strength(password):
            flash(_validate_password_strength(password), "error")
        elif password and password != password2:
            flash("Passwords do not match.", "error")
        else:
            old_image_key = current_user.profile_image_key
            new_image_key = None
            try:
                if profile_image and profile_image.filename:
                    new_image_key = _upload_profile_image(profile_image)
                    current_user.profile_image_key = new_image_key
                elif remove_profile_image:
                    current_user.profile_image_key = None

                current_user.display_name = display_name
                current_user.initials = initials
                current_user.email = email
                current_user.phone = request.form.get("phone", "").strip() or None
                current_user.yacht_club = (
                    request.form.get("yacht_club", "").strip() or None
                )
                current_user.bio = request.form.get("bio", "").strip() or None

                # Public schedule publishing (skippers/admins only)
                if current_user.is_skipper or current_user.is_admin:
                    current_user.schedule_published = (
                        request.form.get("schedule_published") == "on"
                    )
                    if not current_user.schedule_slug:
                        current_user.schedule_slug = (
                            current_user.generate_schedule_slug()
                        )

                current_user.email_opt_in = request.form.get("email_opt_in") == "on"
                avatar_seed = request.form.get("avatar_seed", "").strip()
                current_user.avatar_seed = avatar_seed or None
                if password:
                    current_user.set_password(password)

                # Save notification preferences
                import json

                old_prefs = current_user.notification_preferences.copy()
                prefs = old_prefs.copy()
                if current_user.is_skipper:
                    prefs["rsvp_notification"] = (
                        request.form.get("rsvp_notification") == "on"
                    )
                rsvp_delivery = request.form.get("rsvp_delivery", "per_rsvp")
                if rsvp_delivery in ("per_rsvp", "digest"):
                    prefs["rsvp_delivery"] = rsvp_delivery
                current_user.notification_prefs = json.dumps(prefs)

                # Detect digest → instant switch for flush after commit
                switching_to_instant = (
                    old_prefs.get("rsvp_delivery") == "digest"
                    and prefs.get("rsvp_delivery") == "per_rsvp"
                )

                db.session.commit()
            except ValueError as exc:
                db.session.rollback()
                flash(str(exc), "error")
            except RequestEntityTooLarge:
                db.session.rollback()
                flash(
                    f"Profile picture must be {_profile_image_limit_mb()} MB or smaller.",
                    "error",
                )
            except Exception:
                db.session.rollback()
                if new_image_key:
                    storage.delete_file(new_image_key)
                logger.exception(
                    "Failed to update profile for user %s", current_user.id
                )
                flash("Unable to update profile right now. Please try again.", "error")
            else:
                if old_image_key and old_image_key != current_user.profile_image_key:
                    storage.delete_file(old_image_key)

                # Flush pending digest items when switching to instant
                if switching_to_instant:
                    try:
                        from app.notifications.service import (
                            flush_crew_digest, flush_skipper_digest)

                        if current_user.is_skipper:
                            flush_skipper_digest(current_user)
                        flush_crew_digest(current_user)
                    except Exception:
                        logger.exception(
                            "Failed to flush digest for user %s",
                            current_user.id,
                        )

                flash("Profile updated.", "success")
                return redirect(url_for("auth.profile"))

    # Ensure skippers/admins always have a schedule slug for display
    if (
        current_user.is_skipper or current_user.is_admin
    ) and not current_user.schedule_slug:
        current_user.schedule_slug = current_user.generate_schedule_slug()
        db.session.commit()

    return render_template(
        "profile.html",
        profile_image_max_mb=_profile_image_limit_mb(),
        profile_image_url=_build_profile_image_url(current_user.profile_image_key),
    )


@bp.route("/crew/<int:user_id>")
@login_required
def view_profile(user_id: int):
    user = db.session.get(User, user_id)
    if not user:
        flash("User not found.", "error")
        return redirect(url_for("regattas.index"))
    # Pending users visible only to their skipper or admin
    if user.invite_token:
        if not (current_user.is_admin or user in current_user.crew_members.all()):
            flash("User not found.", "error")
            return redirect(url_for("regattas.index"))
    return render_template(
        "view_profile.html",
        user=user,
        profile_image_url=_build_profile_image_url(user.profile_image_key),
    )


# ---------------------------------------------------------------------------
# Admin: user management
# ---------------------------------------------------------------------------


@bp.route("/admin/users")
@login_required
def admin_users():
    if not current_user.is_admin:
        flash("Access denied.", "error")
        return redirect(url_for("regattas.index"))

    users = User.query.order_by(User.display_name).all()
    return render_template(
        "admin_users.html",
        users=users,
        email_configured=is_email_configured(),
    )


@bp.route("/admin/users/invite", methods=["POST"])
@login_required
def invite_user():
    if not current_user.is_admin:
        flash("Access denied.", "error")
        return redirect(url_for("regattas.index"))

    email = request.form.get("email", "").strip().lower()
    if not email:
        flash("Email is required.", "error")
        return redirect(url_for("auth.admin_users"))

    if User.query.filter_by(email=email).first():
        flash("A user with that email already exists.", "error")
        return redirect(url_for("auth.admin_users"))

    is_skipper = request.form.get("is_skipper") == "on"
    token = secrets.token_urlsafe(32)
    user = User(
        email=email,
        password_hash="pending",
        display_name=email,
        initials="??",
        invite_token=token,
        is_skipper=is_skipper,
        invited_by=current_user.id,
        avatar_seed=User.generate_avatar_seed(),
    )
    db.session.add(user)
    db.session.commit()

    invite_url = url_for("auth.register", token=token, _external=True)

    send_email_invite = request.form.get("send_email_invite") == "on"
    if send_email_invite and is_email_configured():
        try:
            _send_invite_email(email, invite_url, current_user.display_name)
            flash(f"Invite email sent to {email}.", "success")
        except Exception:
            logger.exception("Failed to send invite email to %s", email)
            flash("Failed to send invite email. Copy the link below.", "error")
            flash(f"Invite link: {invite_url}", "success")
    else:
        flash(f"Invite link: {invite_url}", "success")

    return redirect(url_for("auth.admin_users"))


@bp.route("/admin/users/resend-invites", methods=["POST"])
@login_required
def resend_invites():
    if not current_user.is_admin:
        flash("Access denied.", "error")
        return redirect(url_for("regattas.index"))

    if not is_email_configured():
        flash("Email is not configured.", "error")
        return redirect(url_for("auth.admin_users"))

    user_ids = request.form.getlist("user_ids")
    if not user_ids:
        flash("No users selected.", "error")
        return redirect(url_for("auth.admin_users"))

    sent = 0
    failed = 0
    for uid in user_ids:
        user = db.session.get(User, int(uid))
        if not user or not user.invite_token:
            continue
        invite_url = url_for("auth.register", token=user.invite_token, _external=True)
        try:
            _send_invite_email(user.email, invite_url, current_user.display_name)
            sent += 1
        except Exception:
            logger.exception("Failed to resend invite to %s", user.email)
            failed += 1

    if sent:
        flash(f"Invite emails sent to {sent} user(s).", "success")
    if failed:
        flash(f"Failed to send {failed} invite(s).", "error")
    if not sent and not failed:
        flash("No pending users in selection.", "warning")

    return redirect(url_for("auth.admin_users"))


@bp.route("/admin/users/<int:user_id>/edit", methods=["GET", "POST"])
@login_required
def edit_user(user_id: int):
    if not current_user.is_admin:
        flash("Access denied.", "error")
        return redirect(url_for("regattas.index"))

    user = db.session.get(User, user_id)
    if not user:
        flash("User not found.", "error")
        return redirect(url_for("auth.admin_users"))

    if request.method == "POST":
        display_name = request.form.get("display_name", "").strip()
        initials = request.form.get("initials", "").strip().upper()
        email = request.form.get("email", "").strip().lower()
        is_admin = request.form.get("is_admin") == "on"
        is_skipper = request.form.get("is_skipper") == "on"
        password = request.form.get("password", "")
        registration_complete = request.form.get("registration_complete") == "on"

        if not display_name or not initials or not email:
            flash("Name, initials, and email are required.", "error")
        elif len(initials) < 2 or len(initials) > 3 or not initials.isalnum():
            flash("Initials must be 2-3 letters or numbers.", "error")
        elif email != user.email and User.query.filter_by(email=email).first():
            flash("That email is already in use.", "error")
        elif password and _validate_password_strength(password):
            flash(_validate_password_strength(password), "error")
        elif registration_complete and not password:
            flash(
                "A password is required when marking registration complete.",
                "error",
            )
        else:
            user.display_name = display_name
            user.initials = initials
            user.email = email
            user.is_admin = is_admin
            user.is_skipper = is_skipper
            user.phone = request.form.get("phone", "").strip() or None
            user.yacht_club = request.form.get("yacht_club", "").strip() or None
            user.bio = request.form.get("bio", "").strip() or None
            if password:
                user.set_password(password)
            if registration_complete and user.invite_token:
                user.invite_token = None
            db.session.commit()
            flash(f"User '{display_name}' updated.", "success")
            return redirect(url_for("auth.admin_users"))

    return render_template("edit_user.html", user=user)


@bp.route("/admin/users/<int:user_id>/delete", methods=["POST"])
@login_required
def delete_user(user_id: int):
    if not current_user.is_admin:
        flash("Access denied.", "error")
        return redirect(url_for("regattas.index"))

    user = db.session.get(User, user_id)
    if not user:
        flash("User not found.", "error")
    elif user.id == current_user.id:
        flash("You cannot delete yourself.", "error")
    else:
        # Delete profile image from object storage if present.
        if user.profile_image_key:
            storage.delete_file(user.profile_image_key)

        # Delete regattas created by this user (cascades their docs & RSVPs)
        for regatta in Regatta.query.filter_by(created_by=user.id).all():
            db.session.delete(regatta)
        # Delete user's own RSVPs and uploaded documents
        RSVP.query.filter_by(user_id=user.id).delete()
        Document.query.filter_by(uploaded_by=user.id).delete()
        # Clean up skipper_crew associations
        db.session.execute(
            skipper_crew.delete().where(
                (skipper_crew.c.skipper_id == user.id)
                | (skipper_crew.c.crew_id == user.id)
            )
        )
        db.session.delete(user)
        db.session.commit()
        flash(f"User {user.display_name} deleted.", "success")

    return redirect(url_for("auth.admin_users"))


@bp.route("/admin/users/<int:user_id>/impersonate", methods=["POST"])
@login_required
def impersonate(user_id: int):
    if not current_user.is_admin:
        flash("Access denied.", "error")
        return redirect(url_for("regattas.index"))

    if user_id == current_user.id:
        flash("You cannot impersonate yourself.", "error")
        return redirect(url_for("auth.admin_users"))

    target = db.session.get(User, user_id)
    if not target:
        flash("User not found.", "error")
        return redirect(url_for("auth.admin_users"))

    session["impersonating_admin_id"] = current_user.id
    login_user(target)
    flash(f"You are now viewing as {target.display_name}.", "info")
    return redirect(url_for("regattas.index"))


@bp.route("/admin/stop-impersonation", methods=["POST"])
@login_required
def stop_impersonation():
    admin_id = session.pop("impersonating_admin_id", None)
    if not admin_id:
        flash("You are not impersonating anyone.", "warning")
        return redirect(url_for("regattas.index"))

    admin_user = db.session.get(User, admin_id)
    if not admin_user:
        flash("Original admin account not found.", "error")
        return redirect(url_for("regattas.index"))

    login_user(admin_user)
    flash("Returned to your account.", "success")
    return redirect(url_for("regattas.index"))


# ---------------------------------------------------------------------------
# Skipper: crew management
# ---------------------------------------------------------------------------


@bp.route("/create-schedule", methods=["POST"])
@login_required
def create_schedule():
    if not current_user.is_skipper:
        current_user.is_skipper = True
        db.session.commit()
        flash("Your schedule has been created!", "success")
    return redirect(url_for("regattas.index"))


@bp.route("/delete-schedule", methods=["POST"])
@login_required
def delete_schedule():
    if current_user.is_admin:
        flash("Admins cannot delete their schedule.", "error")
        return redirect(url_for("regattas.index"))

    if not current_user.is_skipper:
        flash("You don't have a schedule to delete.", "error")
        return redirect(url_for("regattas.index"))

    confirm_text = request.form.get("confirm_text", "").strip().lower()
    if confirm_text != "delete":
        flash("Please type 'delete' to confirm.", "error")
        return redirect(url_for("regattas.index"))

    # Delete all regattas created by this user (cascades their docs & RSVPs)
    for regatta in Regatta.query.filter_by(created_by=current_user.id).all():
        db.session.delete(regatta)

    # Delete any remaining RSVPs/documents owned by this user on other regattas
    RSVP.query.filter_by(user_id=current_user.id).delete()
    Document.query.filter_by(uploaded_by=current_user.id).delete()

    # Unlink crew members
    db.session.execute(
        skipper_crew.delete().where(skipper_crew.c.skipper_id == current_user.id)
    )

    current_user.is_skipper = False
    db.session.commit()
    flash("Your schedule has been deleted.", "success")
    return redirect(url_for("regattas.index"))


@bp.route("/my-crew")
@login_required
def my_crew():
    if not (current_user.is_admin or current_user.is_skipper):
        flash("Access denied.", "error")
        return redirect(url_for("regattas.index"))

    crew = current_user.crew_members.order_by(func.lower(User.display_name)).all()
    return render_template(
        "my_crew.html",
        crew=[current_user] + crew,
        email_configured=is_email_configured(),
        now=datetime.now(timezone.utc).replace(tzinfo=None),
    )


@bp.route("/crew-view/<int:skipper_id>")
@login_required
def crew_view(skipper_id: int):
    skipper = db.session.get(User, skipper_id)
    if not skipper or skipper not in current_user.skippers:
        flash("Access denied.", "error")
        return redirect(url_for("regattas.index"))
    crew = skipper.crew_members.order_by(func.lower(User.display_name)).all()
    return render_template("crew_view.html", skipper=skipper, crew=[skipper] + crew)


@bp.route("/leave-skipper/<int:skipper_id>", methods=["POST"])
@login_required
def leave_skipper(skipper_id: int):
    skipper = db.session.get(User, skipper_id)
    if not skipper:
        flash("Skipper not found.", "warning")
    elif skipper not in current_user.skippers:
        flash("You are not on that skipper's crew.", "warning")
    else:
        skipper.crew_members.remove(current_user)
        db.session.commit()
        flash(f"You have left {skipper.display_name}'s crew.", "success")

    return redirect(url_for("auth.profile"))


@bp.route("/my-crew/invite", methods=["POST"])
@login_required
def invite_crew():
    if not (current_user.is_admin or current_user.is_skipper):
        flash("Access denied.", "error")
        return redirect(url_for("regattas.index"))

    email = request.form.get("email", "").strip().lower()
    display_name = request.form.get("display_name", "").strip()
    initials = request.form.get("initials", "").strip().upper()
    phone = request.form.get("phone", "").strip() or None

    if not email:
        flash("Email is required.", "error")
        return redirect(url_for("auth.my_crew"))
    if not display_name:
        flash("Name is required.", "error")
        return redirect(url_for("auth.my_crew"))
    if not initials:
        flash("Initials are required.", "error")
        return redirect(url_for("auth.my_crew"))

    existing_user = User.query.filter_by(email=email).first()
    if existing_user:
        # User already exists — just add to crew if not already
        if existing_user in current_user.crew_members.all():
            flash(f"{existing_user.display_name} is already on your crew.", "warning")
        else:
            current_user.crew_members.append(existing_user)
            db.session.commit()
            flash(f"{existing_user.display_name} added to your crew.", "success")
        return redirect(url_for("auth.my_crew"))

    # Create new invited user
    token = secrets.token_urlsafe(32)
    user = User(
        email=email,
        password_hash="pending",
        display_name=display_name,
        initials=initials,
        phone=phone,
        invite_token=token,
        invited_by=current_user.id,
        avatar_seed=User.generate_avatar_seed(),
    )
    db.session.add(user)
    db.session.flush()
    current_user.crew_members.append(user)
    db.session.commit()

    invite_url = url_for("auth.register", token=token, _external=True)

    send_email_invite = request.form.get("send_email_invite") == "on"
    if send_email_invite and is_email_configured():
        try:
            _send_invite_email(email, invite_url, current_user.display_name)
            user.invite_sent_at = datetime.now(timezone.utc)
            db.session.commit()
            flash(f"Invite email sent to {email}.", "success")
        except Exception:
            logger.exception("Failed to send invite email to %s", email)
            flash("Failed to send invite email. Copy the link below.", "error")
            flash(f"Invite link: {invite_url}", "success")
    else:
        flash(f"Invite link: {invite_url}", "success")

    return redirect(url_for("auth.my_crew"))


@bp.route("/my-crew/<int:user_id>/resend-invite", methods=["POST"])
@login_required
def resend_invite(user_id: int):
    if not (current_user.is_admin or current_user.is_skipper):
        flash("Access denied.", "error")
        return redirect(url_for("regattas.index"))

    user = db.session.get(User, user_id)
    if not user or not user.invite_token:
        flash("User not found or already registered.", "error")
        return redirect(url_for("auth.my_crew"))

    if user not in current_user.crew_members.all():
        flash("That user is not on your crew.", "warning")
        return redirect(url_for("auth.my_crew"))

    # Rate limit: one resend per day
    if user.invite_sent_at:
        hours_since = (
            datetime.now(timezone.utc).replace(tzinfo=None) - user.invite_sent_at
        ).total_seconds() / 3600
        if hours_since < 24:
            flash("Invite was already sent today. Try again tomorrow.", "warning")
            return redirect(url_for("auth.my_crew"))

    if not is_email_configured():
        flash("Email is not configured.", "error")
        return redirect(url_for("auth.my_crew"))

    invite_url = url_for("auth.register", token=user.invite_token, _external=True)
    try:
        _send_invite_email(user.email, invite_url, current_user.display_name)
        user.invite_sent_at = datetime.now(timezone.utc)
        db.session.commit()
        flash(f"Invite resent to {user.email}.", "success")
    except Exception:
        logger.exception("Failed to resend invite to %s", user.email)
        flash("Failed to resend invite email.", "error")

    return redirect(url_for("auth.my_crew"))


@bp.route("/my-crew/<int:user_id>/remove", methods=["POST"])
@login_required
def remove_crew(user_id: int):
    if not (current_user.is_admin or current_user.is_skipper):
        flash("Access denied.", "error")
        return redirect(url_for("regattas.index"))

    user = db.session.get(User, user_id)
    if not user:
        flash("User not found.", "error")
    elif user not in current_user.crew_members.all():
        flash("That user is not on your crew.", "warning")
    else:
        current_user.crew_members.remove(user)
        db.session.commit()
        flash(f"{user.display_name} removed from your crew.", "success")

    return redirect(url_for("auth.my_crew"))
