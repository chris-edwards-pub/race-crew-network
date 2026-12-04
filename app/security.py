"""Small security helpers shared across blueprints."""

from urllib.parse import urlparse


def is_safe_redirect_target(target: str | None) -> bool:
    """True if target is a same-site relative path, safe to pass to redirect().

    Rejects absolute URLs, scheme-relative ``//host`` and ``/\\host`` forms, control
    characters, and anything with a scheme or host after normalising backslashes
    (which browsers treat as slashes).
    """
    if not target or not target.startswith("/"):
        return False
    # Browsers drop tabs/newlines, so "/\t/evil.com" would become "//evil.com"
    if any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in target):
        return False
    normalised = target.replace("\\", "/")
    if normalised.startswith("//"):
        return False
    parsed = urlparse(normalised)
    return not parsed.scheme and not parsed.netloc
