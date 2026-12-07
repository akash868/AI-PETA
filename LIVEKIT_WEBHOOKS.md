# LiveKit Cloud webhook setup

The backend receives LiveKit webhooks at `/v1/livekit/webhook`. The repository's
Nginx configuration strips `/api/` before forwarding requests, so the public URL is:

```text
https://aipeta.stacklycloud.com/api/v1/livekit/webhook
```

The handler verifies LiveKit's signed `Authorization` header against the raw body
using `LIVEKIT_API_KEY` and `LIVEKIT_API_SECRET`. It accepts
`application/webhook+json`; no application login token is needed. The LiveKit
signing key must match the backend's configured API key.

## 1. Deploy the current backend

The public endpoint returned HTTP 404 during setup, and the deployed OpenAPI
document had no LiveKit routes. Deploy the current code before enabling delivery.
From the repository directory on the deployment host, with its existing environment,
network, database and certificates available:

```sh
docker compose up -d --build backend
```

This webhook setup does not change the database schema. Apply any pending migrations
required by your deployed live-class version through the normal release process.
The deployed `backend/.env` must contain the same LiveKit project URL, API key and
secret that were verified locally. Do not put these secrets in frontend settings.

An unsigned POST to the public endpoint must return HTTP 401. HTTP 404 means the
route is not deployed or the proxy path is incorrect. HTML or HTTP 405 usually
means the request reached the frontend; include `/api` in the public URL.

## 2. Verify authentication

From `backend` on Windows:

```powershell
# Local handler: no database connection or class changes.
.\venv\Scripts\python.exe -m scripts.check_livekit_webhook

# Public deployment: uses the locally configured LiveKit signing credentials.
.\venv\Scripts\python.exe -m scripts.check_livekit_webhook --url https://aipeta.stacklycloud.com/api/v1/livekit/webhook
```

Both checks must pass: unsigned, invalid-signature and modified-body requests return
401; a correctly signed probe returns 200. The probe uses `room_started`, an event
the current handler acknowledges without modifying attendance or class state.
This verifies the receiver; it does not prove that LiveKit Cloud is registered to
send events.

## 3. Register in LiveKit Cloud

In the project matching `LIVEKIT_URL`, open **Settings → Webhooks → Create new webhook**:

| Setting | Value |
| --- | --- |
| Name | AIPETA live classes |
| URL | `https://aipeta.stacklycloud.com/api/v1/livekit/webhook` |
| Signing API key | The existing key matching backend `LIVEKIT_API_KEY` |

Create one registration for this URL. The handler processes `participant_joined`,
`participant_left`, `room_finished`, `egress_started`, `egress_updated` and
`egress_ended`. Other verified events receive a successful acknowledgement and are
ignored. For recording storage and deployment, see [LIVEKIT_RECORDINGS.md](LIVEKIT_RECORDINGS.md).

Use **Actions → Send a test event** and choose `room_started`; expect a successful
delivery. Then join and leave an assigned live class with a teacher and student
and check attendance and class status. A synthetic probe does not validate those
database updates.

Reference: [LiveKit webhook configuration](https://docs.livekit.io/intro/basics/rooms-participants-tracks/webhooks-events/).
