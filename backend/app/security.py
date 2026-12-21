from collections.abc import Sequence
from dataclasses import dataclass
from functools import lru_cache
from urllib.error import URLError

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient

from app.settings import settings

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class UserContext:
    subject: str
    username: str
    roles: frozenset[str]
    company_codes: frozenset[str]


@lru_cache(maxsize=1)
def get_jwks_client() -> PyJWKClient:
    return PyJWKClient(settings.oidc_jwks_url)


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=401,
        detail="Invalid or missing access token",
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> UserContext:
    if credentials is None:
        raise _unauthorized()

    try:
        signing_key = get_jwks_client().get_signing_key_from_jwt(credentials.credentials)
        claims = jwt.decode(
            credentials.credentials,
            signing_key.key,
            algorithms=["RS256"],
            audience=settings.oidc_audience,
            issuer=settings.oidc_issuer_url,
            options={"require": ["exp", "iat", "sub"]},
        )
    except (jwt.PyJWTError, OSError, URLError):
        raise _unauthorized()

    subject = claims.get("sub")
    username = claims.get("preferred_username", subject)
    realm_access = claims.get("realm_access", {})
    raw_roles = realm_access.get("roles", []) if isinstance(realm_access, dict) else []
    raw_company_codes = claims.get("company_codes", [])

    if not isinstance(subject, str) or not subject or not isinstance(username, str):
        raise _unauthorized()
    if not isinstance(raw_roles, list) or any(not isinstance(role, str) for role in raw_roles):
        raise _unauthorized()

    if isinstance(raw_company_codes, str):
        company_codes: Sequence[str] = raw_company_codes.split(",")
    elif isinstance(raw_company_codes, list):
        company_codes = raw_company_codes
    else:
        raise _unauthorized()

    if any(not isinstance(code, str) for code in company_codes):
        raise _unauthorized()
    normalized_codes = [code.strip() for code in company_codes]
    if any(not code or len(code) != 4 for code in normalized_codes):
        raise _unauthorized()

    return UserContext(
        subject=subject,
        username=username,
        roles=frozenset(raw_roles),
        company_codes=frozenset(normalized_codes),
    )


def require_sales_reader(user: UserContext = Depends(get_current_user)) -> UserContext:
    if not user.roles.intersection({"sales_reader", "sales_analyst", "administrator"}):
        raise HTTPException(status_code=403, detail="Sales read access required")
    if not user.company_codes:
        raise HTTPException(status_code=403, detail="No company-code scope is assigned")
    return user
