# Verification results

Tested on 2026-12-31 locally and on the deployed Vercel/Render/Neon stack.

| Check | Observed result |
|---|---|
| Backend pytest suite, SQLite | 23 passed |
| Same backend pytest suite, locally started PostgreSQL UTF-8 server | 23 passed |
| TypeScript strict type check and Vite production build | Passed |
| Multi-browser Playwright smoke workflow (desktop + independent mobile-emulated context) | Passed |
| Docker Compose boot | Not run; Docker unavailable in test environment |
| Hosted Vercel/Render/Neon verification | Vercel production READY, Render Free live, /ready returned ready; actual Neon SQL confirmed six app tables, 1 closed demo incident and 51 event rows. |
| Actual phone/carrier and human usability | Not measured |

The browser flow created an incident, connected two simulated drones, joined with a second independent mobile-emulated context, synchronized a map point, sent and acknowledged an urgent announcement, verified independently stale camera/live telemetry and live camera/stale telemetry, source disconnection/recovery, and low battery; disconnected/recovered the second context and confirmed deferred message delivery, closed the incident, revoked external access and opened owner review, and opened a separately granted read-only review link in a third independent browser context. No uncaught page errors were reported. The mobile viewport was emulated; this was not a real phone or mobile carrier. A local automated onboarding run measured 0.30 s from opening the link to usable live status (automated typing and local network; not a FlytBase score).

PostgreSQL verification was run against a temporary PostgreSQL server via TCP; SQLite and PostgreSQL both passed the same assertions. An earlier SQL-ASCII test instance returned byte strings and surfaced a compatibility problem; final tests used explicit UTF-8 and PostgreSQL JSONB adapters. The normal browser executable was missing and the standard browser download was blocked; an isolated compatible Chromium runtime completed the smoke test. External map tiles were not available in this restricted environment: map interactions were tested using the grid fallback and real coordinate geometry.

## Hosted verification

- Backend https://incidenthub-api-5lh1.onrender.com/ready returned `{"status":"ready"}`; Render Free Docker deploy of commit 81b18a3 was live.
- Production https://incidenthub-demo.vercel.app was READY and opened without a login prompt.
- Created a fictional incident; connected two synthetic drones; joined in a separate browser tab; verified live participant presence and shared map annotation; sent/acknowledged urgent message; froze camera and saw Stale while telemetry remained Live.
- Automated late join with a warmed backend took 2.225 seconds from opening the invitation to Live; prior broadcast, shared map count and situation brief were immediately visible. This is not a real handset/carrier or human usability score.
- Closed incident and confirmed external access ended; separate read-only reviewer session displayed 14 non-simulator timeline entries and prior message. Neon read-only SQL query confirmed 1 incident, 51 event rows, 1 closed incident, 6 app tables.
- Initial hosted basemap tiles were blocked. Corrected tile URL and origin-only referrer policy, added automatic coordinate-grid fallback and a manual basemap switch. Tile service availability is best effort; map geometry remains functional even without tiles.

## Official outcomes

| Measure | Evidence and gap |
|---|---|
| SM-01 Mobile time-to-live | 0.30s local mobile emulation; 2.225s warmed hosted automated desktop join. Actual handset/carrier measurement pending. |
| SM-02 Unassisted join fraction | Automation joined successfully in local and hosted tests, including late join. Human independent sample and denominator pending. |
| SM-03 Scenario coverage | 34 scenario workflows mapped; eight grouped behavioral tests cover the underlying API/store behaviors, with a browser smoke test for selected flows. Full independent human/UI demonstration of all 34 pending. |
| SM-04 Correct freshness under loss | Unit tests cover all five states, frozen-camera/telemetry independence and disconnected/recovered source; browser independently verified frozen camera, stale telemetry, source disconnection, recovery, low battery, viewer offline/reconnect and deferred delivery. Hosted frozen-camera/live-telemetry also verified. Real network/handset tests pending. |
| SM-05 Late joiner comprehension | Hosted late participant received previous broadcast, map count and brief; independent human explanation test pending. |
| SM-06 Reconstruction | API verified prior annotation version, observation context and read-only closed review; local and hosted browser displayed owner review and independent reviewer access; Neon persisted the event log. Full representative incident reconstruction by independent human reviewer pending. |

## Grouped scenario test evidence

`tests/test_prd_scenarios.py` executes the underlying behaviors for all eight scenario groups on SQLite and PostgreSQL. It is not a claim that every scenario was performed end-to-end by a real participant.

| Group | Automated evidence |
|---|---|
| 6.1 (4) | Four positions, heading, stationary freshness, drone position |
| 6.2 (5) | Context-linked pin, line, versioned boundary, staging point, search sectors |
| 6.3 (5) | Hazard, targeted sighting, site knowledge, authenticated image attachment, flood observation |
| 6.4 (5) | Urgency, direct and team visibility, acknowledgement, deferred delivery; supported dictation not exercised |
| 6.5 (3) | Reference, participant and flexible drone requests; status transitions |
| 6.6 (4) | Five freshness states, independent frozen camera, source loss, low battery, location loss; browser network emulation |
| 6.7 (5) | Utility join, late catch-up, handover, leave, closure |
| 6.8 (3) | Ordered record, linked observations and notifications, historical replay |

## Remaining gaps
- No official simulator specification or simulator endpoint was provided; synthetic adapter and low-rate JPEG frame progression are implemented. This is not actual drone video.
- No load/performance certification; one backend worker and full snapshot stream; no load test beyond the local and hosted smoke workflows.
- Actual phone, carrier-network behavior and independent human usability remain to be verified; local browser network loss is emulated.
- Owner must generate and retain the private closed-review grant before closing the owner tab. The grant is reusable, incident-scoped and read-only; no permanent accounts or owner recovery are implemented.
- Historical video footage is not archived; recorded drone telemetry, metadata and events are available. Synthetic frames are not presented as archived video.
- Media and user-derived positions are exercise data only. No production emergency-use claim.
- Two dependency deprecation warnings appeared in pytest; tests passed.
