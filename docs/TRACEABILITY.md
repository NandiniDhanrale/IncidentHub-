# Requirement mapping

This is a paraphrased engineering matrix. Status means code present; it does **not** imply complete independent validation. See verification for actual test results.

| Req | Implemented workflow | Verification |
|---|---|---|
| FR-1.1 | Start form, incident.created event | API test |
| FR-1.2 | Invite generation, hashed tokens and link | API test |
| FR-1.3 | Browser-only link joining | API test; human onboarding pending |
| FR-1.4 | WebSocket presence, leave, reconnection, participant list | API WebSocket test |
| FR-1.5 | Owner closes; external sessions rejected | API and WS tests |
| FR-1.6 | Scoped token validation on REST, WS and media | API tests |
| FR-2.1 | Incident header, timer and status | Browser smoke test: status and elapsed display |
| FR-2.2 | GPS or clearly labeled demo positions, movement timestamp | API test; GPS validation pending |
| FR-2.3 | Drone position, camera heading cone and synthetic view | Browser smoke and API test |
| FR-2.4 | Shared shapes/boundary revision history | API test |
| FR-3.1 | Common adapter, two synthetic sources | API test; official simulator unavailable |
| FR-3.2 | Drone panel telemetry, position, frame, warning, ages | Browser smoke and API test |
| FR-3.3 | Flexible telemetry keys | API test |
| FR-4.1 | Contextual observations and authenticated media | API test |
| FR-4.2 | Broadcast, direct, team, urgent, delivery and acknowledgement | API test |
| FR-4.3 | GeoJSON point, line, polygon, contextual references | API test |
| FR-4.4 | Frozen annotation revision and recipient context | API test |
| FR-5.1 | Situation brief plus map/messages/requests/timeline | API late-join test; comprehension pending |
| FR-5.2 | Append event log; sequence-based historical reconstruction and separate review grant | API test |
| FR-5.3 | Closed record access only, mutations rejected | API test |

## Scenario checklist (34)
All workflows are provided by the same workspace. Each requires independent demonstration; eight grouped automated tests in tests/test_prd_scenarios.py exercise the underlying API/store behavior of the scenario groups. Browser coverage and real-world verification limits are detailed in VERIFICATION.md.

| ID | Proposed verification interaction |
|---|---|
| 6.1.1 | Crew shares position; operator sees position and heading |
| 6.1.2 | Four responders join and share their positions; commander checks map |
| 6.1.3 | Stationary source displays last movement independently of freshness |
| 6.1.4 | Select drone; inspect heading and map camera cone |
| 6.2.1 | Pin structure and send context-linked message |
| 6.2.2 | Draw restricted line |
| 6.2.3 | Redraw restricted polygon; inspect version |
| 6.2.4 | Mark medical staging point |
| 6.2.5 | Draw separate search-sector polygons and name teams |
| 6.3.1 | Report hazard via map-linked observation |
| 6.3.2 | Mark person location and notify medical team |
| 6.3.3 | Share site-specific observation |
| 6.3.4 | Attach a phone photo or short video to observation |
| 6.3.5 | Start flood incident and share water-level observation |
| 6.4.1 | Broadcast urgent message and acknowledge |
| 6.4.2 | Send direct message; unrelated sessions cannot see it |
| 6.4.3 | Target team or selected individual |
| 6.4.4 | Short urgent alert, prominent acknowledge, supported dictation |
| 6.4.5 | Disconnect recipient; inspect delivery and acknowledgement on reconnect |
| 6.5.1 | Select map point and submit observation request |
| 6.5.2 | Request observation of a participant |
| 6.5.3 | Submit without drone preference; operator chooses drone |
| 6.6.1 | Disconnect client; last-known values marked non-live |
| 6.6.2 | Freeze simulated frame; telemetry remains independent |
| 6.6.3 | Low battery demo; warning |
| 6.6.4 | Stop sending location or disconnect; compare source states |
| 6.7.1 | Join utility responder via invitation |
| 6.7.2 | Late participant views shared brief and timeline |
| 6.7.3 | Record handover context and optionally transfer ownership |
| 6.7.4 | Leave; presence becomes left |
| 6.7.5 | Close; external token and link rejected |
| 6.8.1 | Record sighting, message, acknowledgement and help-arrival observation |
| 6.8.2 | Examine event order and server timestamps |
| 6.8.3 | Select earlier recorded sequence and compare map/context |

## Non-functional mapping
Freshness: five exclusive labels, independent data ages and frame sequence verification. Devices: responsive tabs, large mobile controls. Network: heartbeat, reconnection, snapshot reconciliation, media fetch/pause. Security: high-entropy incident-scoped credentials, server permission checks. Integrity: transactional event append, ordered sequence and readonly closure. See actual test results and limits in Verification.
