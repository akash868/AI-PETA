"""Check local webhook authentication, or a deployed endpoint with --url.

Run from backend: python -m scripts.check_livekit_webhook [--url HTTPS_URL]
The signed probe uses room_started, which the handler acknowledges without
changing attendance or class state. Never prints credentials or signed tokens.
"""

import argparse
import base64
from datetime import timedelta
import hashlib
import json
import time
from urllib.parse import urlsplit
from uuid import uuid4

from livekit import api

from app.services.live_class_services.livekit_service import get_livekit_config


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", help="Full public HTTPS webhook URL to verify")
    args = parser.parse_args()

    if args.url:
        parsed = urlsplit(args.url)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
        ):
            parser.error("--url must be an HTTPS URL without credentials, query or fragment")

        import requests

        client = requests.Session()
        endpoint = args.url
        request_options = {"timeout": 20, "allow_redirects": False}
    else:
        from fastapi import FastAPI
        from fastapi.testclient import TestClient

        from app.api.livekit_webhook_router import router
        from app.core.database import get_db

        app = FastAPI()
        app.include_router(router, prefix="/v1")

        def no_database():
            # This probe must never perform attendance or class queries.
            yield None

        app.dependency_overrides[get_db] = no_database
        client = TestClient(app)
        endpoint = "/v1/livekit/webhook"
        request_options = {"follow_redirects": False}

    _, api_key, api_secret = get_livekit_config()
    body = json.dumps({
        "event": "room_started",
        "id": str(uuid4()),
        "createdAt": str(int(time.time())),
    }).encode()
    digest = base64.b64encode(hashlib.sha256(body).digest()).decode()
    token = (
        api.AccessToken(api_key, api_secret)
        .with_ttl(timedelta(minutes=1))
        .with_sha256(digest)
        .to_jwt()
    )
    checks = (
        ("unsigned request rejected", body, None, 401),
        ("invalid signature rejected", body, "invalid-token", 401),
        ("modified payload rejected", body + b" ", token, 401),
        ("signed probe acknowledged", body, token, 200),
    )
    failed = False
    try:
        for label, payload, authorization, expected_status in checks:
            headers = {"Content-Type": "application/webhook+json"}
            if authorization:
                headers["Authorization"] = authorization
            response = client.post(
                endpoint, data=payload, headers=headers, **request_options
            )
            passed = response.status_code == expected_status
            if passed and expected_status == 200:
                passed = response.json() == {
                    "received": True,
                    "processed": False,
                    "event": "room_started",
                }
            print(f"{'PASS' if passed else 'FAIL'}: {label} (HTTP {response.status_code})")
            failed |= not passed
        if failed:
            print("Check deployment, /api proxy routing, and the signing API key.")
        else:
            print("Webhook routing and signature verification passed.")
        return int(failed)
    finally:
        client.close()


if __name__ == "__main__":
    raise SystemExit(main())
