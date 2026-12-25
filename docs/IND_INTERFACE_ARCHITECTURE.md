# OWN-JARVIS Independent Interface (ind-interface)

## Goal

Provide each device/user on the trusted home LAN with an independent, browser-rendered JARVIS HUD inspired by the existing Mark LVIII desktop interface. This is not desktop mirroring. Each profile must have isolated authentication, conversation history, settings, files, and live UI state.

The Windows host remains the owner of the existing AI runtime. The first implementation should use a shared AI engine with serialized/controlled request handling rather than launching one model/runtime per browser. Per-user data must never be broadcast to other profiles.

## Repository baseline inspected

- The repository's GitHub default branch is currently `publish/initial-import`; the existing `main` branch contains the working project and is the base for this feature.
- `main.py` owns the live Gemini session, audio streams, action execution, memory integration, and the existing desktop UI lifecycle.
- `ui.py` is a compatibility entry point that re-exports the Qt HUD implementation.
- `gui/window.py`, `gui/hud.py`, `gui/look.py`, `gui/widgets.py`, `gui/theme.py`, and `gui/style.py` implement the Mark LVIII desktop interface and its visual language.
- `dashboard/server.py` runs a FastAPI dashboard server. It currently has one process-wide command queue, one process-wide WebSocket client set, one shared transcript/history list, one shared phone-audio queue, process-wide pending pairing keys, and token-to-key mappings. Those structures are not yet tenant-isolated.
- `dashboard/static/app.html` is a simple remote chat dashboard, not a browser version of the Qt HUD.
- `dashboard/static/login.html` is a one-time pairing-key screen. The current pairing flow is device-oriented, not a multi-profile account system.
- The dashboard can use HTTP on port 8000 or HTTPS on port 8001 depending on configuration. Do not assume port 8000 is always the actual application listener.

## Non-negotiable invariants

1. Do not change or destabilize the existing single-user desktop JARVIS runtime while adding LAN clients.
2. Do not launch a separate Gemini model/session per browser by default. Use a bounded shared-engine adapter until true concurrent engine sessions are proven safe and affordable.
3. A user's commands, transcript events, uploads, device tokens, profile settings, and voice stream must be scoped to that authenticated profile.
4. Never broadcast private user events to all connected WebSockets. Replace global broadcast with profile-scoped delivery and explicitly defined host-wide public status events only.
5. Never trust a profile ID supplied by the browser. Derive the profile from the authenticated server-side token/session.
6. Store passwords using a modern password hash (Argon2id preferred; use a maintained supported library). Never store plaintext passwords or reusable PINs.
7. Use secure random session tokens, expiry, logout/revocation, login throttling, CSRF/origin protections appropriate to the transport, and HTTPS for non-local/untrusted networks.
8. Uploaded files must be stored and listed per profile; prevent path traversal, filename collisions, and cross-profile downloads.
9. Bound concurrent requests, queued work, audio buffers, WebSocket connections, upload size, and per-profile resource use.
10. Preserve the existing Remote Control pairing flow until the new profile login is implemented and tested. Do not silently break current phone access.
11. Keep the desktop Qt HUD and all existing command/action functionality intact. Reuse its design language in the browser UI; do not attempt to embed or stream the Qt window.
12. Do not commit secrets, local API keys, certificates, tokens, uploads, or personal data.

## Target architecture

- **Host process:** existing OWN-JARVIS process and FastAPI server.
- **Identity layer:** profile records, password hashes, roles (at minimum owner and standard user), account lifecycle, and per-profile device sessions.
- **Session layer:** authenticated profile context resolved server-side for every HTTP and WebSocket request.
- **Conversation layer:** separate transcript/session metadata per profile. The shared engine adapter accepts a profile-scoped request context and returns events only to that profile.
- **Engine scheduler:** bounded queue and concurrency policy; one active live-engine turn at a time until the current Gemini/audio architecture is verified safe for concurrent turns.
- **File layer:** per-profile upload directories and authorization checks on every list/download/delete operation.
- **Browser HUD:** responsive, interactive adaptation of the existing cyan/teal Mark LVIII interface, with independent client state per authenticated profile.
- **Admin/owner controls:** profile creation/disable/reset, active device/session revocation, host health and resource limits. Ordinary profiles cannot administer other accounts or inspect host secrets.

## Phased implementation

### Phase 0 — Audit (this commit)

Record the current architecture and security boundaries before modifying runtime behavior.

### Phase 1 — Identity and data model (initial implementation committed)

Implemented in `dashboard/identity.py` and exposed through profile API routes in `dashboard/server.py`:

- SQLite-backed owner/user profiles with unique usernames and active/disabled status.
- One-time first-run owner setup secret, stored locally outside source control.
- PBKDF2-HMAC-SHA256 password hashes with random per-password salts.
- Random bearer sessions with 12-hour expiry, hashed token storage, logout, owner revocation, and profile-disable revocation.
- Owner-only profile creation/listing/disable controls.
- IP-based login throttling and minimum 12-character passwords.
- Unit tests in `tests/test_identity.py`.

The existing pairing-key login remains available for the legacy dashboard during migration. The new identity endpoints are an identity foundation only: existing command, transcript, file, audio, and WebSocket flows are still shared and MUST NOT be treated as tenant-isolated until Phase 2 is complete. Per-profile settings and schema migration/versioning remain follow-up work.

### Phase 2 — Tenant-scoped dashboard backend

Introduce authenticated profile context and scoped WebSocket subscriptions, transcript storage, commands, voice input, and file operations. Replace global broadcast/queues only after an explicit routing design exists. Keep legacy routes compatible or provide a controlled migration path.

### Phase 3 — Independent browser HUD

Build the responsive Mark LVIII-inspired browser HUD with login/profile state, private conversation feed, live status, command entry, voice controls, and per-profile files. Reuse the established desktop palette and visual motifs; do not modify the Qt interface unless a separately justified integration is required.

### Phase 4 — Resource governance

Add bounded queues, per-profile request limits, connection limits, idle expiry, upload quotas, and owner-visible health metrics. Avoid multiplying heavyweight model/audio runtimes.

### Phase 5 — Verification

Test two or more simultaneous profiles in separate browser contexts and verify that:
- neither profile can read the other's transcript, files, settings, or device tokens;
- WebSocket events are delivered only to the intended profile;
- command and voice requests are correctly attributed;
- logout/revocation invalidates active sessions;
- legacy desktop controls still work;
- host resource limits reject or queue excess work predictably;
- the original desktop app still starts and works.

## Immediate next engineering task

Complete Phase 1 verification on a clean Windows checkout, then implement Phase 2 tenant-scoped command routing, transcript persistence, WebSocket delivery, audio queues, and file storage. Do not connect the new profile login to shared legacy command routes until those paths enforce profile ownership.


## Phase 2 — Initial tenant isolation and admin audit (partial)

Implemented:
- Profile-scoped conversation persistence in `dashboard/tenant.py`.
- Profile history endpoint: `GET /api/profile/history`.
- Profile-scoped WebSocket endpoint: `/ws/profile?token=...`; legacy shared WebSocket rejects new profile tokens.
- Profile-originated assistant log delivery is directed only to the active profile connection.
- Owner-only audit endpoints: `GET /api/admin/audit`, optional `flagged_only=true`, and `POST /api/admin/audit/{event_id}/reviewed`.
- User questions and assistant log events are retained in the tenant database for owner review.
- Transparent heuristic review flags for selected credential theft, malware/persistence, unauthorized-access and data-exfiltration wording. Flags are review prompts, not proof of wrongdoing or automatic enforcement.
- Automated tenant tests cover per-profile history, rule flags, benign questions and review marking.

Important safety boundary:
- The existing desktop app has one shared Gemini Live conversation. Feeding multiple users' prompts into that one live session would mix their private context. Profile command submission therefore returns HTTP 503 with an explicit "isolated AI sessions are not enabled yet" message; the profile WebSocket reports the same limitation. No profile prompt is passed into the shared legacy engine.
- Phone microphone streaming and per-profile file upload/download are not yet enabled for profile sessions. The old pairing-key routes remain legacy and are not a substitute for the new multi-user isolation.
- The active-profile broadcast context is a transitional adapter only. Full isolation requires a dedicated model/session context per profile (or a verified stateless request adapter), per-profile voice queues, and per-profile file storage before profile chat can be enabled.
- Admin audit records contain user questions and assistant log text. This is privileged monitoring: make this visible in the login/privacy notice before opening accounts to other people, restrict owner credentials, and retain logs only as long as needed.
