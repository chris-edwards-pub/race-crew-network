"""Verify that an SNS HTTP(S) notification really came from AWS.

See https://docs.aws.amazon.com/sns/latest/dg/sns-verify-signature-of-message.html
"""

import base64
import logging
import re
from functools import lru_cache
from urllib.parse import urlparse

import requests
from cryptography import x509
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding

logger = logging.getLogger(__name__)

# SNS endpoints: sns.<region>.amazonaws.com (and .com.cn in China regions)
_SNS_HOST_RE = re.compile(r"^sns\.[a-z0-9-]+\.amazonaws\.com(\.cn)?$")

_NOTIFICATION_KEYS = (
    "Message",
    "MessageId",
    "Subject",
    "Timestamp",
    "TopicArn",
    "Type",
)
_SUBSCRIPTION_KEYS = (
    "Message",
    "MessageId",
    "SubscribeURL",
    "Timestamp",
    "Token",
    "TopicArn",
    "Type",
)


def is_sns_url(url: str | None) -> bool:
    """True if url is an https URL on an AWS SNS host (for SigningCertURL / SubscribeURL)."""
    if not url:
        return False
    parsed = urlparse(url)
    return parsed.scheme == "https" and bool(_SNS_HOST_RE.match(parsed.hostname or ""))


def string_to_sign(payload: dict) -> str | None:
    """Build the canonical string SNS signs, or None for an unknown message type."""
    msg_type = payload.get("Type")
    if msg_type == "Notification":
        keys = _NOTIFICATION_KEYS
    elif msg_type in ("SubscriptionConfirmation", "UnsubscribeConfirmation"):
        keys = _SUBSCRIPTION_KEYS
    else:
        return None
    parts = []
    for key in keys:
        if key == "Subject" and payload.get(key) is None:
            continue  # Subject is optional and omitted when absent
        value = payload.get(key)
        if value is None:
            return None
        parts.append(f"{key}\n{value}\n")
    return "".join(parts)


@lru_cache(maxsize=8)
def _load_cert(cert_url: str) -> x509.Certificate:
    resp = requests.get(cert_url, timeout=10)
    resp.raise_for_status()
    return x509.load_pem_x509_certificate(resp.content)


def verify_sns_message(payload: dict, expected_topic_arn: str | None = None) -> bool:
    """True only if payload carries a valid AWS SNS signature (and matches the topic, if set)."""
    if expected_topic_arn and payload.get("TopicArn") != expected_topic_arn:
        logger.warning("SNS message for unexpected topic rejected")
        return False

    cert_url = payload.get("SigningCertURL")
    if not is_sns_url(cert_url):
        logger.warning("SNS message with untrusted SigningCertURL rejected")
        return False

    version = str(payload.get("SignatureVersion", ""))
    if version == "1":
        algorithm = hashes.SHA1()  # mandated by SNS SignatureVersion 1
    elif version == "2":
        algorithm = hashes.SHA256()
    else:
        return False

    canonical = string_to_sign(payload)
    signature = payload.get("Signature")
    if canonical is None or not signature:
        return False

    try:
        cert = _load_cert(cert_url)
        cert.public_key().verify(
            base64.b64decode(signature),
            canonical.encode("utf-8"),
            padding.PKCS1v15(),
            algorithm,
        )
    except (InvalidSignature, ValueError, TypeError, requests.RequestException) as e:
        logger.warning("SNS signature verification failed: %s", type(e).__name__)
        return False
    return True
