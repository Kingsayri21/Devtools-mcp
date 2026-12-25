"""JWT bearer-token verification (HS256 shared secret or JWKS-backed RS256/ES256)."""

import logging

import jwt
from jwt import PyJWKClient

from devtools_mcp.auth.policy import Principal
from devtools_mcp.config import Settings
from devtools_mcp.errors import AuthenticationError, ConfigurationError

logger = logging.getLogger(__name__)


class TokenVerifier:
    def __init__(
        self,
        *,
        secret: str | None,
        jwks_url: str | None,
        issuer: str | None,
        audience: str | None,
        algorithms: list[str],
    ) -> None:
        if not secret and not jwks_url:
            raise ConfigurationError("Either a JWT secret or a JWKS URL is required.")
        if not issuer or not audience:
            raise ConfigurationError("JWT issuer and audience must both be configured.")
        if any(a.lower() == "none" for a in algorithms):
            raise ConfigurationError("The 'none' algorithm is forbidden.")
        self._secret = secret
        self._jwks = PyJWKClient(jwks_url) if jwks_url else None
        self._issuer = issuer
        self._audience = audience
        self._algorithms = algorithms

    @classmethod
    def from_settings(cls, s: Settings) -> "TokenVerifier":
        return cls(
            secret=s.jwt_secret.get_secret_value() if s.jwt_secret else None,
            jwks_url=s.jwt_jwks_url,
            issuer=s.jwt_issuer,
            audience=s.jwt_audience,
            algorithms=s.algorithm_list,
        )

    def verify(self, token: str) -> Principal:
        try:
            key = self._jwks.get_signing_key_from_jwt(token).key if self._jwks else self._secret
            claims = jwt.decode(
                token,
                key,  # type: ignore[arg-type]
                algorithms=self._algorithms,
                audience=self._audience,
                issuer=self._issuer,
                leeway=30,
                options={"require": ["exp", "sub", "iss", "aud"]},
            )
        except jwt.PyJWTError as exc:
            logger.info("jwt_rejected", extra={"reason": type(exc).__name__})
            raise AuthenticationError("Invalid or expired token.") from exc

        raw = claims.get("scope", claims.get("scp", ""))
        scopes = raw.split() if isinstance(raw, str) else [str(x) for x in raw]
        return Principal(subject=str(claims["sub"]), scopes=frozenset(scopes))
