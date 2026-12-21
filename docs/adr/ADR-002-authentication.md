# ADR-002: OIDC authentication and company-code authorization

## Status

Accepted for the local learning POC.

## Decision

Use Keycloak as the local OIDC provider. The React SPA authenticates with Authorization Code
and PKCE (S256), keeps access tokens in memory, and sends bearer tokens to FastAPI. FastAPI
validates JWT signatures using the realm JWKS and validates issuer and API audience on every
request. Sales endpoints require a sales-read role and constrain every query to the user's
company-code claim.

## Rationale

This keeps the local stack self-contained and demonstrates standards-based OIDC without
introducing a production identity dependency. Authorization remains server-side; UI role
checks are never treated as enforcement.

## Trade-offs

The SPA can access its in-memory access token, and the local Keycloak realm uses HTTP and
development settings. This is appropriate only for synthetic local data. Before handling
sensitive or production data, use the enterprise identity provider and prefer a BFF with
server-held tokens, secure HttpOnly cookies, CSRF defenses, and server-side session expiry.
