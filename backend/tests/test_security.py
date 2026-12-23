import base64
import json
import time
from collections.abc import Mapping

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from app import security
from app.settings import settings


class FakeSigningKey:
    def __init__(self, key: rsa.RSAPublicKey) -> None:
        self.key = key


class FakeJwksClient:
    def __init__(self, key: rsa.RSAPublicKey) -> None:
        self.key = key

    def get_signing_key_from_jwt(self, token: str) -> FakeSigningKey:
        return FakeSigningKey(self.key)


def create_token(
    private_key: rsa.RSAPrivateKey,
    *,
    audience: str = settings.oidc_audience,
) -> str:
    now = int(time.time())
    header = {"alg": "RS256", "kid": "test-key", "typ": "JWT"}
    payload = {
        "iss": settings.oidc_issuer_url,
        "aud": audience,
        "iat": now,
        "exp": now + 60,
        "sub": "user-123",
        "preferred_username": "analyst",
        "realm_access": {"roles": ["sales_reader"]},
        "company_codes": "1000,2000",
    }

    def encode_segment(value: Mapping[str, object]) -> str:
        encoded = json.dumps(value, separators=(",", ":")).encode("utf-8")
        return base64.urlsafe_b64encode(encoded).rstrip(b"=").decode("ascii")

    signing_input = f"{encode_segment(header)}.{encode_segment(payload)}"
    signature = private_key.sign(
        signing_input.encode("ascii"),
        padding.PKCS1v15(),
        hashes.SHA256(),
    )
    encoded_signature = base64.urlsafe_b64encode(signature).rstrip(b"=").decode("ascii")
    return f"{signing_input}.{encoded_signature}"


def test_current_user_validates_and_extracts_token_claims(monkeypatch: pytest.MonkeyPatch) -> None:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    monkeypatch.setattr(
        security,
        "get_jwks_client",
        lambda: FakeJwksClient(private_key.public_key()),
    )
    credentials = HTTPAuthorizationCredentials(
        scheme="Bearer",
        credentials=create_token(private_key),
    )

    user = security.get_current_user(credentials)

    assert user.subject == "user-123"
    assert user.username == "analyst"
    assert user.roles == {"sales_reader"}
    assert user.company_codes == {"1000", "2000"}


def test_current_user_rejects_wrong_audience(monkeypatch: pytest.MonkeyPatch) -> None:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    monkeypatch.setattr(
        security,
        "get_jwks_client",
        lambda: FakeJwksClient(private_key.public_key()),
    )
    credentials = HTTPAuthorizationCredentials(
        scheme="Bearer",
        credentials=create_token(private_key, audience="other-api"),
    )

    with pytest.raises(HTTPException) as error:
        security.get_current_user(credentials)

    assert error.value.status_code == 401
