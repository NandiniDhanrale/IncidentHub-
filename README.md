# IncidentHub

A browser-based incident coordination MVP. It combines temporary incident access, a shared GIS map, simulated drones, communications, explicit data freshness and a durable reviewable record. All exercise inputs are fictional; this is **not a certified emergency response tool**.

## Run locally without Docker (recommended on an 8 GB laptop)

Requires Python 3.12+ and Node.js 24 (Vite 8 also supports compatible recent Node versions).

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
python -m uvicorn backend.main:app --port 8000
```

In another terminal:

```bash
cd frontend
npm ci
npm run dev -- --host 127.0.0.1
```

Open http://127.0.0.1:5173. The default database is a local SQLite file. A configured PostgreSQL URL selects PostgreSQL instead. Both use the same event model and self-initializing SQL schema.

## Docker

```bash
docker compose up --build
```

Open http://localhost:5173. Database storage is persistent via a Docker volume. Docker is not needed for the local development path.

## Demonstrate

1. Fill the example incident details and create it.
2. Click **Connect demo drones**. These are synthetic, not real aircraft.
3. Click **Invite**; copy the link into a separate browser context/device. Join with a name and responder team.
4. Draw a point, line or polygon on the map. Update its geometry via its popup; the old revision remains in history.
5. Select a map point and share a demo position or explicitly allow browser GPS. Share an observation, photo/video, or contextual message.
6. Send an urgent announcement and acknowledge it from the other session. Use the requests tab to request a drone observation.
7. Use demo failure controls to show delayed/stale/disconnected telemetry, frozen imagery and low-battery warning. Disconnect/reconnect a participant's browser.
8. Join with a late participant and inspect the current brief, map, messages, observations and timeline.
9. Close the incident. External sessions and invitations stop working. The owner sees the read-only timeline and can select an earlier event to reconstruct state.

Browser sessions are temporary and tab-scoped. After closure, click **Share review** as operator to generate a private, reusable read-only link for an authorized reviewer. Save that link securely before closing your owner tab. No permanent accounts.

## Cloud deployment

See [Deployment](docs/DEPLOYMENT.md). Vercel serves the frontend; a Render container hosts the long-running API and WSS server; a Neon PostgreSQL database persists state and small attachments. No paid services or credentials are included. Deployment is **not yet provisioned**.

## Testing

```bash
python -m pytest -q
cd frontend && npm ci && npm run build
```

Browser scenario (from repository root, with both servers running):
```bash
python -m playwright install chromium
python tests/browser_smoke.py
```

The test results and remaining validation gaps are in [Verification](docs/VERIFICATION.md).

## Design

- [Design document](docs/DESIGN.md)
- [Requirements and scenario traceability](docs/TRACEABILITY.md)
- [Walkthrough](docs/WALKTHROUGH.md)
- [Deployment](docs/DEPLOYMENT.md)

API schema: http://127.0.0.1:8000/docs. No official simulator resources were available in this workspace; the adapter uses deterministic synthetic telemetry and camera frames.
