"""Run a read-only LiveKit API connectivity check using backend settings."""

import asyncio
from urllib.parse import urlsplit, urlunsplit

import aiohttp
from fastapi import HTTPException
from livekit import api

from app.services.live_class_services.livekit_service import get_livekit_config


async def main() -> int:
    try:
        livekit_url, api_key, api_secret = get_livekit_config()
    except HTTPException:
        print("FAILED: Set LIVEKIT_URL, LIVEKIT_API_KEY and LIVEKIT_API_SECRET.")
        return 1

    parsed_url = urlsplit(livekit_url)
    if (
        parsed_url.scheme not in {"ws", "wss", "http", "https"}
        or not parsed_url.hostname
        or parsed_url.username is not None
        or parsed_url.password is not None
        or parsed_url.query
        or parsed_url.fragment
    ):
        print("FAILED: LIVEKIT_URL must be a server URL without credentials, query or fragment.")
        return 1

    scheme = {"wss": "https", "ws": "http"}.get(parsed_url.scheme, parsed_url.scheme)
    api_url = urlunsplit(parsed_url._replace(scheme=scheme))

    print("LiveKit host:", parsed_url.hostname, flush=True)
    print("API credentials loaded: yes", flush=True)

    client = api.LiveKitAPI(
        api_url,
        api_key=api_key,
        api_secret=api_secret,
        timeout=aiohttp.ClientTimeout(total=15),
        failover=False,
    )

    try:
        response = await client.room.list_rooms(
            api.ListRoomsRequest()
        )
        print("SUCCESS: LiveKit API is reachable and credentials were accepted.")
        print("Active rooms:", len(response.rooms))
        return 0

    except api.ServerError as exc:
        print("FAILED: LiveKit API rejected the request.")
        print("Status:", getattr(exc, "status", "unknown"))
        print("Code:", getattr(exc, "code", "unknown"))
        return 1

    except asyncio.TimeoutError:
        print("FAILED: LiveKit request timed out after 15 seconds.")
        return 1

    except aiohttp.ClientError as exc:
        print("FAILED: LiveKit network/TLS request failed:", type(exc).__name__)
        if isinstance(exc, aiohttp.ClientConnectorError):
            print("Connection error:", exc.os_error)
        return 1

    finally:
        await client.aclose()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
