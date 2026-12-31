# Verification results

Tested on 2026-12-31 in a local development environment.

| Check | Observed result |
|---|---|
| Backend pytest suite, SQLite | 15 passed |
| Same backend pytest suite, locally started PostgreSQL UTF-8 server | 15 passed |
| TypeScript strict type check and Vite production build | Passed |
| Multi-browser Playwright smoke workflow (desktop + independent mobile-emulated context) | Passed |
| Docker Compose boot | Not run; Docker unavailable in test environment |
| Hosted Vercel/Render/Neon verification | Not run; infrastructure not provisioned |
| Actual phone/carrier and human usability | Not measured |

The browser flow created an incident, connected two simulated drones, joined with a second independent mobile-emulated context, synchronized a map point, sent and acknowledged an urgent announcement, disconnected/recovered the second context, closed the incident, revoked external access and opened owner review, and opened a separately granted read-only review link in a third independent browser context. No uncaught page errors were reported. The mobile viewport was emulated; this was not a real phone or mobile carrier. A local automated onboarding run measured 0.33 s from opening the link to usable live status (automated typing and local network; not a FlytBase score).

PostgreSQL verification was run against a temporary PostgreSQL server via TCP; SQLite and PostgreSQL both passed the same assertions. An earlier SQL-ASCII test instance returned byte strings and surfaced a compatibility problem; final tests used explicit UTF-8 and PostgreSQL JSONB adapters. The normal browser executable was missing and the standard browser download was blocked; an isolated compatible Chromium runtime completed the smoke test. External map tiles were not available in this restricted environment: map interactions were tested using the grid fallback and real coordinate geometry.

## Official outcomes

| Measure | Evidence and gap |
|---|---|
| SM-01 Mobile time-to-live | 0.33s automated local mobile viewport. Actual handset/carrier measurement pending. |
| SM-02 Unassisted join fraction | Automation joined successfully. Human independent sample and denominator pending. |
| SM-03 Scenario coverage | 34 scenario workflows mapped in traceability. Representative tests executed; all 34 have not been individually exercised. |
| SM-04 Correct freshness under loss | Unit tests cover all five states, frozen-camera/telemetry independence and disconnected/recovered source; browser offline/reconnect tested. Exhaustive per-source mobile tests pending. |
| SM-05 Late joiner comprehension | Public messages and snapshot catch-up tested; independent human explanation test pending. |
| SM-06 Reconstruction | API verified prior annotation version, observation context and read-only closed review; browser displayed owner review and independent reviewer access. Full representative incident reconstruction by independent human reviewer pending. |

## Remaining gaps
- No official simulator specification or simulator endpoint was provided; synthetic adapter and low-rate JPEG frame progression are implemented. This is not actual drone video.
- No load/performance certification; one backend worker, full snapshot stream and local test evidence only.
- Human usability, actual phone and deployed connectivity must be verified before submission; browser network loss is emulated.
- Owner must generate and retain the private closed-review grant before closing the owner tab. The grant is reusable, incident-scoped and read-only; no permanent accounts or owner recovery are implemented.
- Historical video footage is not archived; recorded drone telemetry, metadata and events are available. Synthetic frames are not presented as archived video.
- Media and user-derived positions are exercise data only. No production emergency-use claim.
- Two dependency deprecation warnings appeared in pytest; tests passed.
