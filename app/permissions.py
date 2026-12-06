"""Role-based permission decorators and helpers."""

from functools import wraps

from flask import flash, redirect, url_for
from flask_login import current_user


def require_admin(f):
    """Decorator: deny access unless current_user is admin."""

    @wraps(f)
    def decorated(*args, **kwargs):
        if not current_user.is_admin:
            flash("Access denied.", "error")
            return redirect(url_for("regattas.index"))
        return f(*args, **kwargs)

    return decorated


def require_skipper(f):
    """Decorator: deny access unless current_user is skipper or admin."""

    @wraps(f)
    def decorated(*args, **kwargs):
        if not (current_user.is_admin or current_user.is_skipper):
            flash("Access denied.", "error")
            return redirect(url_for("regattas.index"))
        return f(*args, **kwargs)

    return decorated


def can_manage_regatta(user, regatta) -> bool:
    """True if user can edit/delete this regatta (owner or admin)."""
    if user.is_admin:
        return True
    return user.is_skipper and regatta.created_by == user.id


def can_set_crew_rsvp(user, regatta, crew_user) -> bool:
    """True if user can set RSVP for crew_user on this regatta.

    Allowed for: admin, or regatta owner if crew_user is in their crew.
    """
    if user.is_admin:
        return True
    if regatta.created_by == user.id and crew_user in user.crew_members.all():
        return True
    return False


def can_view_regatta(user, regatta) -> bool:
    """True if user may see this regatta and its documents.

    Allowed for: anyone who can RSVP (admin, owner, owner's crew), or anyone at all when
    the owner's public schedule page exists and is published (the regatta is public there).
    """
    if can_rsvp_to_regatta(user, regatta):
        return True
    creator = regatta.creator
    return bool(creator and creator.schedule_slug and creator.schedule_published)


def can_rsvp_to_regatta(user, regatta) -> bool:
    """True if user can RSVP to this regatta.

    Allowed for: admin, regatta owner, crew of the regatta owner.
    """
    if user.is_admin:
        return True
    if regatta.created_by == user.id:
        return True
    # Check if user is crew of the regatta creator
    creator = regatta.creator
    if creator and user in creator.crew_members.all():
        return True
    return False
