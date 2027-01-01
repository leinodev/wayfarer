"""A fake OpenID provider for tests: signs real RS256 id_tokens, serves JWKS, checks PKCE.

It plugs into app.core.oauth through an httpx.MockTransport, so the production code runs
unchanged against it.
"""

import base64
import hashlib
import json
import time
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qs

import httpx
import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa

GOOGLE = {
    "issuer": "https://accounts.google.test",
    "authorize": "https://accounts.google.test/auth",
    "token": "https://oauth2.google.test/token",
    "jwks": "https://www.google.test/certs",
    "client_id": "google-client-id",
}
APPLE = {
    "issuer": "https://appleid.apple.test",
    "authorize": "https://appleid.apple.test/auth/authorize",
    "token": "https://appleid.apple.test/auth/token",
    "jwks": "https://appleid.apple.test/auth/keys",
    "client_id": "com.wayfarer.web",
}

_RSA = rsa.generate_private_key(public_exponent=65537, key_size=2048)
APPLE_SIGNING_KEY = ec.generate_private_key(ec.SECP256R1())
APPLE_SIGNING_PEM = APPLE_SIGNING_KEY.private_bytes(
    serialization.Encoding.PEM,
    serialization.PrivateFormat.PKCS8,
    serialization.NoEncryption(),
).decode()


def challenge_for(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode()).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


@dataclass
class Grant:
    claims: dict[str, Any]
    challenge: str


@dataclass
class FakeProvider:
    conf: dict[str, str]
    kid: str = "test-key-1"
    grants: dict[str, Grant] = field(default_factory=dict)
    token_requests: list[dict[str, str]] = field(default_factory=list)

    def jwks(self) -> dict[str, Any]:
        public = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(_RSA.public_key()))
        return {"keys": [public | {"kid": self.kid, "use": "sig", "alg": "RS256"}]}

    def id_token(self, **claims: Any) -> str:
        now = int(time.time())
        body = {
            "iss": self.conf["issuer"],
            "aud": self.conf["client_id"],
            "iat": now,
            "exp": now + 600,
        } | claims
        return jwt.encode(body, _RSA, algorithm="RS256", headers={"kid": self.kid})

    def approve(self, code: str, challenge: str, **claims: Any) -> None:
        """The user signed in at the provider; the next token request for `code` succeeds."""
        self.grants[code] = Grant(claims, challenge)

    def handle(self, request: httpx.Request) -> httpx.Response | None:
        url = str(request.url)
        if url == self.conf["jwks"]:
            return httpx.Response(200, json=self.jwks())
        if url != self.conf["token"]:
            return None
        form = {k: v[0] for k, v in parse_qs(request.content.decode()).items()}
        self.token_requests.append(form)
        grant = self.grants.pop(form.get("code", ""), None)
        if grant is None or challenge_for(form.get("code_verifier", "")) != grant.challenge:
            return httpx.Response(400, json={"error": "invalid_grant"})
        if form.get("client_id") != self.conf["client_id"]:
            return httpx.Response(401, json={"error": "invalid_client"})
        return httpx.Response(
            200,
            json={
                "access_token": "at",
                "token_type": "Bearer",
                "id_token": self.id_token(**grant.claims),
            },
        )


def transport(*providers: FakeProvider) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        for provider in providers:
            response = provider.handle(request)
            if response is not None:
                return response
        return httpx.Response(404)

    return httpx.MockTransport(handler)
