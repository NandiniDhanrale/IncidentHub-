# IncidentHub — Technical design

## Problem and scope
A temporary shared operational workspace brings an operator and responders into one incident without long-lived accounts. Information from multiple sources is presented with its age and connection state, while collaboration and history are stored in a single record. This MVP is a simulation exercise, not a deployed public-safety capability.

## User journeys
- Operator: start incident, invite, view multiple drone feeds, coordinate requests and close.
- External responder: join a secure link, view map, consent to location, send an observation or targeted message and acknowledge warnings.
- Incoming commander: use situation brief, active hazards, requests, recent messages and timeline; record handover.
- Operator reviewer: view closed record and reconstruct its state at any stored event.

## Architecture
```mermaid
flowchart TD
  A[Owner browser] --> F[React and Leaflet]
  B[Mobile responder] --> F
  C[Reviewer] --> F
  F -->|REST HTTPS and WSS| API[FastAPI single worker]
  API --> S[Simulator adapter]
  API --> P[Incident permission checks]
  API --> DB[(PostgreSQL event log and snapshot)]
  S --> API
  API --> DB
```

The client is a static Vite SPA. Map drawing uses Leaflet click-based geometry creation with versioned GeoJSON. FastAPI supplies command endpoints and a WebSocket snapshot subscription. PostgreSQL is the intended hosted store; SQLite is a development fallback. No external broker: a single application process owns simulator and connection management. State is authoritative on the server.

## Data model
```mermaid
erDiagram
  INCIDENTS ||--o{ EVENTS : records
  INCIDENTS ||--o{ SESSIONS : scopes
  INCIDENTS ||--o{ INVITES : grants
  INCIDENTS ||--o{ MEDIA : stores
  INCIDENTS ||--o{ COMMANDS : deduplicates
```

The incident row keeps materialized current state in PostgreSQL JSONB (SQLite JSON text). Each event has incident ID, sequence number, server timestamp, actor, type, patch and audience. In a transaction, the event updates current state and appends its record; notification is after commit. A command has an incident/actor/idempotency key. Replay applies patches in sequence until the desired event. The state maps contain participants, drones, annotations, observations, messages, observation requests, incident status and timestamps. Attachments are limited to 5 MiB and stored in the database separately (base64), retrieved with incident session authorization. This minimizes cloud accounts at the cost of database storage efficiency.

Data is recorded at server acceptance time. The product does not claim unsynchronized, disconnected client clocks establish exact real-world ordering. Annotation revisions are copied into message/observation context. Deliveries and explicit acknowledgement are recorded, not presumed human understanding.

## Interfaces
- POST /api/v1/incidents: create and issue opaque session/invitation.
- POST /api/v1/join: exchange invitation and display identity for a session.
- GET /api/v1/incidents/{id}/snapshot: authorized current state.
- POST /api/v1/incidents/{id}/invite: new invitation (owner).
- POST /api/v1/incidents/{id}/command: aggregate command with idempotency key.
- POST/GET /api/v1/incidents/{id}/media: validated attachment upload/retrieval.
- GET /api/v1/incidents/{id}/frame/{drone}: authenticated synthetic frame.
- GET /api/v1/incidents/{id}/review?at={sequence}: closed record and reconstruction.
- POST /api/v1/incidents/{id}/review-access: operator creates an independent read-only credential for a closed incident.
- WS /ws/incidents/{id}: first frame authenticates session; snapshot and heartbeat protocol.

Snapshot messages contain a sequence and server time; clients discard old snapshots. The stream coalesces updates, uses a timeout and a heartbeat, and obtains a new complete authorized snapshot on reconnect. This trades increased snapshot bandwidth for simple loss recovery and avoids missed delta races. Media is fetched independently, only on demand, and the drone frame view can pause. No background ping is sent to evade hosting sleep.

## Freshness
States are mutually exclusive for each source: unavailable (no valid datum), disconnected (source/viewer connection lost), stale (>15s since last valid update), delayed (>5s to 15s), live (≤5s). Simulator cadence is 3s; browser location sampling is about 4s. The UI recalculates age every second using a server offset and retains last valid state when offline. Position, telemetry and actual decoded camera-frame progression are separate checks. A stationary GPS or synthetic position continues to refresh its timestamps while last movement remains unchanged; at ten minutes the UI flags lack of movement, without asserting danger. Warning status is tied to telemetry age.

## Security
Opaque 256-bit random tokens, SHA-256 hashes in persistent storage, bearer transport, explicit CORS and WebSocket origins, per-incident session validation on all routes, owner permission for close/revocation/simulation, direct/group message audience checks and media access checks. Invite tokens are only in link and server hash, URL is replaced after successful join, referrer disabled. Session credentials live in tab-scoped sessionStorage due to separate hosting domains. No permanent identities; owner can explicitly transfer operator privilege to an ops-team participant. Closing disables writes, live participation and invite redemption; operator review is read-only. Operator-issued review links carry separate high-entropy credentials in the URL fragment, which is removed immediately when loaded; reviewers cannot write or delegate access. The UI escapes text through React. No actual identity vetting or emergency-grade hardening is claimed. A user who previously downloaded media can retain it; closure controls future access.

## Simulator
The common adapter returns normalized drone objects with source time, position, heading, flexible telemetry dictionary, independent frame metadata, warning and connection state. The development source supplies two different telemetry schemas, a new field after several ticks, and deterministic synthetic JPEG frames. Each frame has a sequence number and is decoded before UI freshness is refreshed. Owner-only failure controls allow delay, staleness, freeze, disconnect and low battery. This is not official FlytBase hardware, video footage or an official simulator adapter.

## Deployment and constraints
Static frontend on Vercel, persistent FastAPI container on Render, Neon database. See deployment instructions. Free-tier behavior, actual mobile carrier performance, official simulator compatibility and browser support require confirmation. The prototype uses base64 media in the same DB, a single worker, periodic snapshots and three-second simulated frame cadence rather than full-motion WebRTC. No true production load, DR, security audit or human factors validation has been done. Maps rely on external OSM tiles; markers and geometry remain visible if tiles fail, on a grid background. This is a fictional exercise and must not be used in operational emergencies.
