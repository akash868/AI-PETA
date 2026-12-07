# Live class recordings to S3

Teachers can start/stop recording using the red recording control in the classroom.
Stopping records an MP4 directly to S3; no browser download/upload is needed.
Leaving as the teacher requests a stop before disconnecting. Classes created with
`record_automatically=true` start recording when the assigned teacher's signed
`participant_joined` webhook arrives. Repeated joins do not create duplicate jobs.

## Backend settings

Use the same LiveKit project credentials as classroom connections:

```dotenv
LIVEKIT_URL=wss://your-project.livekit.cloud
LIVEKIT_API_KEY=your-server-api-key
LIVEKIT_API_SECRET=your-server-api-secret
AWS_S3_BUCKET_NAME=your-private-bucket
AWS_REGION=your-bucket-region
AWS_ACCESS_KEY_ID=your-server-access-key
AWS_SECRET_ACCESS_KEY=your-server-secret-key
# AWS_SESSION_TOKEN=required-if-using-temporary-credentials
```

Existing S3 credentials, Secrets Manager (`SECRET_NAME`), or the boto3 credential
chain are supported. Alternatively, set both `AWS_EGRESS_ACCESS_KEY_ID` and
`AWS_EGRESS_SECRET_ACCESS_KEY` for dedicated recording credentials, with optional
`AWS_EGRESS_SESSION_TOKEN`, `AWS_EGRESS_S3_BUCKET`, and `AWS_EGRESS_REGION`.
Missing dedicated bucket/region values fall back to the regular S3 settings.
Temporary credentials must remain valid until the recording upload finishes.
Keep all credentials on the backend.

The egress credentials need `s3:PutObject` on
`arn:aws:s3:::YOUR_BUCKET/live-class-recordings/*`. The backend needs `s3:GetObject`
on that prefix to verify uploads and generate signed playback links. Include the
relevant KMS permissions if the bucket requires a customer managed KMS key. The
bucket can remain private. Public access is unnecessary.

LiveKit Cloud provides Egress. Self-hosted LiveKit deployments must run an Egress
worker connected to the same LiveKit/Redis deployment.

### If recording cannot start

The start API and saved recording status report specific causes for rejected
credentials, missing rooms, recording limits, unavailable Egress, and common S3
configuration failures. Failed jobs returned by LiveKit are also marked failed
immediately, with their Egress ID retained for investigation. Restart or redeploy
the backend after updating it, then retry to get the new error; existing failed
rows retain the message from their original attempt.

For a generic failure, inspect the backend log entry beginning `LiveKit failed
to start recording` and the matching LiveKit Cloud Egress job. A successful room
API connection or S3 bucket check alone does not verify that a recording can
start and upload. Confirm the full start, stop, upload, and playback sequence in
a live class before treating recording as operational.

## Deployment

Apply migrations before starting the updated backend:

```powershell
# From backend, using the environment that runs the application:
.\venv\Scripts\python.exe -m alembic upgrade head
```

Migration `e3b1c7d9a620` adds `LIVE_CLASS_RECORDING` to the MySQL file attachment
scope enum. Without it, S3 upload succeeds but the application cannot register
the recording file. Restart the backend and rebuild/redeploy the frontend.

Configure the signed webhook endpoint as described in
[LIVEKIT_WEBHOOKS.md](LIVEKIT_WEBHOOKS.md), including egress events. Automatic
recording requires the teacher join webhook. Manual recording works without
it; polling recovers completion while the teacher is in the classroom.

## Lifecycle and verification

The teacher/admin endpoints, relative to `/v1`, are:

- `POST /live-classes/{class_id}/recording/start`
- `POST /live-classes/{class_id}/recording/stop`
- `GET /live-classes/{class_id}/recording`

Each verifies access to the assigned class. UI states are `IDLE`, `STARTING`,
`ACTIVE`, `STOPPING`, `SAVED`, and `FAILED`. Recordings remain `PROCESSING` in the
database until LiveKit finishes and the backend verifies a nonempty S3 object.
The output key is `live-class-recordings/{class_id}/{recording_id}.mp4`.
An attachment containing the bucket, key, size and uploader is then linked to the
recording. Playback uses the existing authorized, presigned S3 URL endpoint.

Both LiveKit's singular `file` result and repeated `file_results` are supported.
Earlier false failures are reconciled from authoritative LiveKit results on the
next status poll or completion webhook. Duplicate completion events are safe.

Run isolated regression tests without calling LiveKit, AWS, or the configured DB:

```powershell
.\venv\Scripts\python.exe -m unittest test_live_class_recording -q
.\venv\Scripts\python.exe -m scripts.check_livekit_webhook
```

References: [composite recording](https://docs.livekit.io/transport/media/ingress-egress/egress/composite-recording/)
and [LiveKit Egress API](https://docs.livekit.io/reference/other/egress/api/).
