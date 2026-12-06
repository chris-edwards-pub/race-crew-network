"""Tests for the security-review fixes: SNS webhook signatures (#1), document/location
URL schemes (#2), SSRF-safe URL fetching (#4) and document access control (#5)."""

import base64
import json
from datetime import date, datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.x509.oid import NameOID

from app.email import sns
from app.models import RSVP, Document, Regatta, User
from app.security import fetch_public_url, is_http_url

CERT_URL = "https://sns.us-east-1.amazonaws.com/SimpleNotificationService-test.pem"
TOPIC = "arn:aws:sns:us-east-1:123456789012:ses-feedback"


# --- SNS signature verification (#1) ---


@pytest.fixture(scope="module")
def signing_key():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "sns.amazonaws.com")])
    now = datetime.now(timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(1)
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=1))
        .sign(key, hashes.SHA256())
    )
    return key, cert


@pytest.fixture()
def trusted_cert(signing_key):
    """Serve the test certificate instead of fetching from AWS."""
    sns._load_cert.cache_clear()
    with patch("app.email.sns._load_cert", return_value=signing_key[1]):
        yield
    sns._load_cert.cache_clear()


def _signed(payload: dict, key, version: str = "2") -> dict:
    payload = {
        "TopicArn": TOPIC,
        "MessageId": "msg-1",
        "Timestamp": "2026-12-04T12:00:00.000Z",
        "SignatureVersion": version,
        "SigningCertURL": CERT_URL,
        **payload,
    }
    algorithm = hashes.SHA256() if version == "2" else hashes.SHA1()
    canonical = sns.string_to_sign(payload).encode()
    payload["Signature"] = base64.b64encode(
        key.sign(canonical, padding.PKCS1v15(), algorithm)
    ).decode()
    return payload


def _bounce(email: str) -> dict:
    return {
        "Type": "Notification",
        "Message": json.dumps(
            {
                "notificationType": "Bounce",
                "bounce": {
                    "bounceType": "Permanent",
                    "bouncedRecipients": [{"emailAddress": email}],
                },
            }
        ),
    }


def _user(db, email="victim@example.com"):
    user = User(email=email, display_name="Victim", initials="VI", email_opt_in=True)
    user.set_password("password")
    db.session.add(user)
    db.session.commit()
    return user


class TestSnsVerification:
    @pytest.mark.parametrize("version", ["1", "2"])
    def test_valid_signature(self, signing_key, trusted_cert, version):
        payload = _signed(_bounce("a@example.com"), signing_key[0], version)
        assert sns.verify_sns_message(payload) is True

    def test_valid_signature_with_subject(self, signing_key, trusted_cert):
        payload = _signed(
            {**_bounce("a@example.com"), "Subject": "Amazon SES Email Event"},
            signing_key[0],
        )
        assert "Subject\nAmazon SES Email Event\n" in sns.string_to_sign(payload)
        assert sns.verify_sns_message(payload) is True
        payload["Subject"] = "Changed"
        assert sns.verify_sns_message(payload) is False

    def test_canonical_string_order(self):
        payload = {
            "Type": "Notification",
            "Message": "m",
            "MessageId": "id",
            "Timestamp": "t",
            "TopicArn": "arn",
        }
        assert sns.string_to_sign(payload) == (
            "Message\nm\nMessageId\nid\nTimestamp\nt\nTopicArn\narn\nType\nNotification\n"
        )

    def test_tampered_message_rejected(self, signing_key, trusted_cert):
        payload = _signed(_bounce("a@example.com"), signing_key[0])
        payload["Message"] = payload["Message"].replace(
            "a@example.com", "b@example.com"
        )
        assert sns.verify_sns_message(payload) is False

    def test_untrusted_cert_url_rejected(self, signing_key, trusted_cert):
        payload = _signed(_bounce("a@example.com"), signing_key[0])
        payload["SigningCertURL"] = "https://evil.example.com/cert.pem"
        assert sns.verify_sns_message(payload) is False

    def test_wrong_topic_rejected(self, signing_key, trusted_cert):
        payload = _signed(_bounce("a@example.com"), signing_key[0])
        assert sns.verify_sns_message(payload, "arn:aws:sns:us-east-1:1:other") is False
        assert sns.verify_sns_message(payload, TOPIC) is True

    def test_unknown_signature_version_rejected(self, signing_key, trusted_cert):
        payload = _signed(_bounce("a@example.com"), signing_key[0])
        payload["SignatureVersion"] = "3"
        assert sns.verify_sns_message(payload) is False

    @pytest.mark.parametrize(
        "url,ok",
        [
            ("https://sns.us-east-1.amazonaws.com/x", True),
            ("https://sns.cn-north-1.amazonaws.com.cn/x", True),
            ("http://sns.us-east-1.amazonaws.com/x", False),
            ("https://sns.us-east-1.amazonaws.com.evil.com/x", False),
            ("https://evil.com/sns.us-east-1.amazonaws.com", False),
            (None, False),
        ],
    )
    def test_is_sns_url(self, url, ok):
        assert sns.is_sns_url(url) is ok


class TestSesWebhookSecurity:
    @pytest.fixture(autouse=True)
    def _pin_topic(self, app):
        app.config["SES_SNS_TOPIC_ARN"] = TOPIC

    def test_rejected_when_topic_not_configured(
        self, app, db, client, signing_key, trusted_cert
    ):
        app.config["SES_SNS_TOPIC_ARN"] = ""
        user = _user(db)
        resp = client.post(
            "/webhooks/ses",
            data=json.dumps(_signed(_bounce(user.email), signing_key[0])),
            content_type="application/json",
        )
        assert resp.status_code == 403
        db.session.refresh(user)
        assert user.email_opt_in is True

    def test_other_topic_rejected(self, app, db, client, signing_key, trusted_cert):
        user = _user(db)
        payload = _bounce(user.email)
        payload["TopicArn"] = "arn:aws:sns:us-east-1:999999999999:attacker-topic"
        resp = client.post(
            "/webhooks/ses",
            data=json.dumps(_signed(payload, signing_key[0])),
            content_type="application/json",
        )
        assert resp.status_code == 403
        db.session.refresh(user)
        assert user.email_opt_in is True

    def test_unsigned_bounce_is_rejected(self, app, db, client):
        user = _user(db)
        resp = client.post(
            "/webhooks/ses",
            data=json.dumps(_bounce(user.email)),
            content_type="application/json",
        )
        assert resp.status_code == 403
        db.session.refresh(user)
        assert user.email_opt_in is True

    def test_forged_subscription_does_not_fetch(self, app, client):
        payload = {
            "Type": "SubscriptionConfirmation",
            "SubscribeURL": "http://169.254.169.254/latest/meta-data/",
        }
        with patch("app.email.routes.requests.get") as mock_get:
            resp = client.post(
                "/webhooks/ses",
                data=json.dumps(payload),
                content_type="application/json",
            )
        assert resp.status_code == 403
        mock_get.assert_not_called()

    def test_signed_bounce_is_processed(
        self, app, db, client, signing_key, trusted_cert
    ):
        user = _user(db)
        resp = client.post(
            "/webhooks/ses",
            data=json.dumps(_signed(_bounce(user.email), signing_key[0])),
            content_type="application/json",
        )
        assert resp.status_code == 200
        db.session.refresh(user)
        assert user.email_opt_in is False

    def test_signed_subscription_with_non_sns_url_not_fetched(
        self, app, client, signing_key, trusted_cert
    ):
        payload = _signed(
            {
                "Type": "SubscriptionConfirmation",
                "Message": "confirm",
                "Token": "tok",
                "SubscribeURL": "https://evil.example.com/confirm",
            },
            signing_key[0],
        )
        with patch("app.email.routes.requests.get") as mock_get:
            resp = client.post(
                "/webhooks/ses",
                data=json.dumps(payload),
                content_type="application/json",
            )
        assert resp.status_code == 200
        mock_get.assert_not_called()

    def test_topic_arn_config_enforced(
        self, app, db, client, signing_key, trusted_cert
    ):
        app.config["SES_SNS_TOPIC_ARN"] = "arn:aws:sns:us-east-1:1:other"
        user = _user(db)
        resp = client.post(
            "/webhooks/ses",
            data=json.dumps(_signed(_bounce(user.email), signing_key[0])),
            content_type="application/json",
        )
        assert resp.status_code == 403
        db.session.refresh(user)
        assert user.email_opt_in is True


# --- Document / location URL schemes (#2) ---


def _regatta(db, owner, **kwargs):
    regatta = Regatta(
        name="Test Regatta",
        location="Lake",
        start_date=date.today() + timedelta(days=10),
        created_by=owner.id,
        **kwargs,
    )
    db.session.add(regatta)
    db.session.commit()
    return regatta


def _doc(db, regatta, owner, url="https://example.com/nor.pdf"):
    doc = Document(regatta_id=regatta.id, doc_type="NOR", url=url, uploaded_by=owner.id)
    db.session.add(doc)
    db.session.commit()
    return doc


class TestUrlHelpers:
    @pytest.mark.parametrize(
        "url,ok",
        [
            ("https://example.com/a.pdf", True),
            ("http://example.com", True),
            ("javascript:alert(1)", False),
            ("JavaScript:alert(1)", False),
            ("data:text/html,<script>", False),
            ("//example.com", False),
            ("example.com", False),
            ("", False),
            (None, False),
        ],
    )
    def test_is_http_url(self, url, ok):
        assert is_http_url(url) is ok

    def test_http_url_filter(self, app):
        f = app.jinja_env.filters["http_url"]
        assert f("https://example.com") == "https://example.com"
        assert f("javascript:alert(1)") == "#"


class TestDocumentUrls:
    def test_upload_rejects_javascript_url(
        self, app, db, logged_in_skipper, skipper_user
    ):
        regatta = _regatta(db, skipper_user)
        logged_in_skipper.post(
            f"/regattas/{regatta.id}/upload",
            data={"doc_type": "NOR", "doc_url": "javascript:alert(document.cookie)"},
        )
        assert Document.query.filter_by(regatta_id=regatta.id).count() == 0

    def test_upload_accepts_https_url(self, app, db, logged_in_skipper, skipper_user):
        regatta = _regatta(db, skipper_user)
        logged_in_skipper.post(
            f"/regattas/{regatta.id}/upload",
            data={"doc_type": "NOR", "doc_url": "https://example.com/nor.pdf"},
        )
        assert Document.query.filter_by(regatta_id=regatta.id).count() == 1

    def test_stored_javascript_url_not_rendered(
        self, app, db, logged_in_skipper, skipper_user
    ):
        regatta = _regatta(db, skipper_user, location_url="javascript:alert(2)")
        _doc(db, regatta, skipper_user, url="javascript:alert(1)")
        body = logged_in_skipper.get("/").get_data(as_text=True)
        assert "Test Regatta" in body
        assert "javascript:alert" not in body

    def test_stored_javascript_url_not_rendered_on_public_schedule(
        self, app, db, client, skipper_user
    ):
        skipper_user.schedule_slug = "skipper-pub"
        skipper_user.schedule_published = True
        regatta = _regatta(db, skipper_user, location_url="javascript:alert(2)")
        _doc(db, regatta, skipper_user, url="javascript:alert(1)")
        body = client.get("/schedule/skipper-pub").get_data(as_text=True)
        assert "Test Regatta" in body
        assert "javascript:alert" not in body

    def test_download_does_not_redirect_to_javascript(
        self, app, db, logged_in_skipper, skipper_user
    ):
        regatta = _regatta(db, skipper_user)
        doc = _doc(db, regatta, skipper_user, url="javascript:alert(1)")
        resp = logged_in_skipper.get(f"/docs/{doc.id}")
        assert resp.status_code == 302
        assert "javascript" not in resp.headers["Location"]

    def test_location_url_javascript_replaced_with_maps(
        self, app, db, logged_in_skipper, skipper_user
    ):
        regatta = _regatta(db, skipper_user)
        logged_in_skipper.post(
            f"/regattas/{regatta.id}/edit",
            data={
                "name": "Test Regatta",
                "location": "Lake",
                "start_date": regatta.start_date.isoformat(),
                "location_url": "javascript:alert(1)",
            },
        )
        db.session.refresh(regatta)
        assert regatta.location_url.startswith("https://www.google.com/maps/search/")


class TestCalendarFeedUrls:
    def test_ics_skips_non_http_location_url(self, app, db, client, skipper_user):
        skipper_user.calendar_token = "tok-123"
        regatta = _regatta(db, skipper_user, location_url="javascript:alert(1)")
        db.session.add(
            RSVP(regatta_id=regatta.id, user_id=skipper_user.id, status="yes")
        )
        db.session.commit()
        body = client.get("/calendar/tok-123.ics").get_data(as_text=True)
        assert "Test Regatta" in body
        assert "javascript" not in body


# --- SSRF-safe fetching (#4) ---


def _response(status=200, location=None, text="ok"):
    resp = MagicMock()
    resp.status_code = status
    resp.is_redirect = location is not None
    resp.headers = (
        {"Location": location} if location else {"Content-Type": "text/plain"}
    )
    resp.text = text
    return resp


class TestFetchPublicUrl:
    @patch("app.security.is_private_host", side_effect=lambda h: h != "example.com")
    @patch("app.security.requests.get")
    def test_redirect_to_metadata_blocked(self, mock_get, _private):
        mock_get.return_value = _response(
            302, "http://169.254.169.254/latest/meta-data/"
        )
        with pytest.raises(ValueError, match="private"):
            fetch_public_url("https://example.com/page")
        assert mock_get.call_count == 1
        assert mock_get.call_args.kwargs["allow_redirects"] is False

    @patch("app.security.is_private_host", return_value=False)
    @patch("app.security.requests.get")
    def test_public_redirect_followed(self, mock_get, _private):
        mock_get.side_effect = [_response(301, "/new"), _response(text="final")]
        resp = fetch_public_url("https://example.com/old")
        assert resp.text == "final"
        assert mock_get.call_args.args[0] == "https://example.com/new"

    @patch("app.security.is_private_host", return_value=False)
    @patch("app.security.requests.get")
    def test_too_many_redirects(self, mock_get, _private):
        mock_get.return_value = _response(302, "https://example.com/loop")
        with pytest.raises(ValueError, match="Too many redirects"):
            fetch_public_url("https://example.com/loop")

    def test_non_http_scheme_rejected(self):
        with pytest.raises(ValueError):
            fetch_public_url("file:///etc/passwd")

    def test_private_host_rejected_without_request(self):
        with patch("app.security.requests.get") as mock_get:
            with pytest.raises(ValueError, match="private"):
                fetch_public_url("http://127.0.0.1/")
        mock_get.assert_not_called()


# --- Document access control (#5) ---


def _other_skipper(db):
    other = User(
        email="other@test.com", display_name="Other", initials="OT", is_skipper=True
    )
    other.set_password("password")
    db.session.add(other)
    db.session.commit()
    return other


def _login(client, email):
    client.post("/login", data={"email": email, "password": "password"})


class TestDocumentAccess:
    def test_owner_crew_can_download(self, app, db, logged_in_crew, skipper_user):
        doc = _doc(db, _regatta(db, skipper_user), skipper_user)
        resp = logged_in_crew.get(f"/docs/{doc.id}")
        assert resp.headers["Location"] == "https://example.com/nor.pdf"

    def test_unrelated_user_cannot_download(self, app, db, client, skipper_user):
        skipper_user.schedule_published = False
        doc = _doc(db, _regatta(db, skipper_user), skipper_user)
        _other_skipper(db)
        _login(client, "other@test.com")
        resp = client.get(f"/docs/{doc.id}")
        assert resp.status_code == 302
        assert "example.com/nor.pdf" not in resp.headers["Location"]

    def test_published_schedule_docs_visible_to_any_user(
        self, app, db, client, skipper_user
    ):
        skipper_user.schedule_slug = "skipper-pub"
        skipper_user.schedule_published = True
        doc = _doc(db, _regatta(db, skipper_user), skipper_user)
        _other_skipper(db)
        _login(client, "other@test.com")
        resp = client.get(f"/docs/{doc.id}")
        assert resp.headers["Location"] == "https://example.com/nor.pdf"

    def test_admin_can_download(self, app, db, logged_in_client, skipper_user):
        skipper_user.schedule_published = False
        doc = _doc(db, _regatta(db, skipper_user), skipper_user)
        resp = logged_in_client.get(f"/docs/{doc.id}")
        assert resp.headers["Location"] == "https://example.com/nor.pdf"

    def test_missing_doc_same_response_as_forbidden(self, app, db, logged_in_crew):
        resp = logged_in_crew.get("/docs/99999")
        assert resp.status_code == 302

    def test_orphaned_doc_cannot_be_deleted(
        self, app, db, logged_in_skipper, skipper_user
    ):
        doc = Document(
            regatta_id=99999,
            doc_type="NOR",
            url="https://x.com",
            uploaded_by=skipper_user.id,
        )
        db.session.add(doc)
        db.session.commit()
        doc_id = doc.id
        logged_in_skipper.post(f"/docs/{doc_id}/delete")
        assert db.session.get(Document, doc_id) is not None
