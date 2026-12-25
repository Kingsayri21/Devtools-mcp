"""Dev/ops helper: mint a signed JWT for local testing (HS256 only).

devtools-mcp-token --sub alice --scopes "repo:read code:search" --ttl 3600
"""

import argparse
import time

import jwt

from devtools_mcp.config import get_settings


def main() -> None:
    parser = argparse.ArgumentParser(description="Mint a development access token")
    parser.add_argument("--sub", required=True)
    parser.add_argument("--scopes", default="repo:read")
    parser.add_argument("--ttl", type=int, default=3600, help="lifetime in seconds")
    args = parser.parse_args()

    s = get_settings()
    if not (s.jwt_secret and s.jwt_issuer and s.jwt_audience):
        raise SystemExit("Set DEVTOOLS_JWT_SECRET, DEVTOOLS_JWT_ISSUER and DEVTOOLS_JWT_AUDIENCE.")
    now = int(time.time())
    claims = {
        "sub": args.sub,
        "iss": s.jwt_issuer,
        "aud": s.jwt_audience,
        "iat": now,
        "exp": now + args.ttl,
        "scope": args.scopes,
    }
    print(jwt.encode(claims, s.jwt_secret.get_secret_value(), algorithm="HS256"))


if __name__ == "__main__":
    main()
