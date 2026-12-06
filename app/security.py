"""Small security helpers shared across blueprints."""

import ipaddress
from socket import getaddrinfo
from urllib.parse import urljoin, urlparse

import requests

MAX_REDIRECTS = 5


def is_http_url(url: str | None) -> bool:
    """True if url is an absolute http(s) URL with a host (rejects javascript:, data:, etc.)."""
    if not url:
        return False
    try:
        parsed = urlparse(url.strip())
    except ValueError:
        return False
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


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


def is_private_host(hostname: str) -> bool:
    """True if hostname resolves to any non-public IP (SSRF guard). Unresolvable counts as private."""
    try:
        results = getaddrinfo(hostname, None)
        for _, _, _, _, sockaddr in results:
            ip = ipaddress.ip_address(sockaddr[0])
            if (
                ip.is_private
                or ip.is_loopback
                or ip.is_reserved
                or ip.is_link_local
                or ip.is_multicast
                or ip.is_unspecified
            ):
                return True
    except Exception:
        return True
    return False


def validate_public_http_url(url: str) -> None:
    """Raise ValueError unless url is http(s) and its host resolves only to public IPs."""
    parsed = urlparse(url)
    if not parsed.scheme or not parsed.hostname:
        raise ValueError("Invalid URL.")
    if parsed.scheme not in ("http", "https"):
        raise ValueError("Only HTTP and HTTPS URLs are supported.")
    if is_private_host(parsed.hostname):
        raise ValueError("URLs pointing to private networks are not allowed.")


def fetch_public_url(
    url: str,
    *,
    timeout: float = 15,
    headers: dict | None = None,
    max_redirects: int = MAX_REDIRECTS,
) -> requests.Response:
    """GET a user-supplied URL, re-validating every redirect hop against the SSRF guard.

    requests would otherwise follow redirects itself, so a public URL could 302 to an
    internal address (e.g. cloud metadata) after only the first host was checked.
    """
    for _ in range(max_redirects + 1):
        validate_public_http_url(url)
        resp = requests.get(
            url, timeout=timeout, headers=headers, allow_redirects=False
        )
        if resp.is_redirect:
            location = resp.headers.get("Location", "")
            resp.close()
            url = urljoin(url, location)
            continue
        return resp
    raise ValueError("Too many redirects.")
