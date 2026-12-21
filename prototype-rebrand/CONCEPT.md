# APEX CUE — Commercial Rebrand, Full UI Revamp & Strict Auth Prototype Concept

> **Status:** Conceptual prototype & visual mockups only (completely isolated from the active AimKing `v23-apex` build pipeline).

---

## 1. Visual Identity & End-to-End UI Revamp

Instead of inheriting AimKing's dated blue-gradient launcher and cluttered in-game modal, the commercial rebrand (**APEX CUE**) uses a unified **Obsidian & Brushed Champagne-Gold** precision design language across every touchpoint:

| Token | Value | Usage |
| :--- | :--- | :--- |
| `bg.canvas` | `#0B0E14` | Primary screen / overlay backdrop |
| `bg.surface` | `#131822` | Elevated cards & panels (`92%` alpha in-game) |
| `border.hairline` | `#2A3140` / `#C9A44B` | Subtle neutral dividers / active gold highlight |
| `accent.gold` | `#E2BA5B` | Primary CTA, active pills, Pro tier badges |
| `status.healthy` | `#34D399` | Verified HWID, `READY`, `CLEAN` pool |
| `status.warn` | `#F59E0B` | Active cooldown (`Stealth !`), elevated heat |
| `status.danger` | `#EF4444` | Revoked key, HWID mismatch, `SHADOW POOL` |

### Mockup Screens (Generated in `mockups/`)
1. **`mockups/01_login_license_gate.jpg` — Strict Login & HWID License Gate**
   - Blocks entry into the launcher until the user authenticates with a valid license key + passcode and passes hardware signature verification (`HWID LOCKED • TLS 1.3`).
   - Surfaces real-time binding status (`Device Signature: Verified`), edge server latency, and self-service `Request HWID Reset` (rate-limited server-side).
2. **`mockups/02_launcher_dashboard.jpg` — Revamped Launcher Dashboard**
   - Replaces the legacy marketing banner and broken reseller links with: Subscription & HWID status card, 3-slot Account Vault (`Acc 1 / Acc 2 / Acc 3`), live 2×2 bankroll/protection telemetry (`Today Net`, `20G WR`, `Stealth Heat`, `Pool Status`), 1-tap mode presets (`Stealth Grind`, `Balanced Profit`, `High-Roller`), and a sticky `LAUNCH 8 BALL POOL` CTA.
3. **`mockups/03_ingame_floating_hud.jpg` — Revamped In-Game Floating HUD**
   - Sleek landscape translucent obsidian panel (`92%` alpha, `1px` gold hairline border) with a 4-tab vertical rail (`Aim`, `AutoPlay`, `AutoQueue`, `Stealth`), unified live telemetry banner (`STRIKE -> 5M Prize (Bet 2.5M) | Next Break: 77% | Pool: CLEAN`), clean 3-column pill toggles, and quick `Reset Break` / `Reset Brain` controls.

---

## 2. Database Selection: Neon PostgreSQL vs Firebase

For a **commercial, strictly-licensed product** with hardware binding, single-session locks, reseller key batches, and anti-abuse enforcement, **Neon PostgreSQL (serverless Postgres) behind a thin API layer (Cloudflare Workers or Node.js 24)** is the stronger primary architecture.

| Engineering Criterion | Neon PostgreSQL + Edge API (Recommended) | Firebase (Auth + Firestore) |
| :--- | :--- | :--- |
| **Strict License & Single-Session Locks** | **Native ACID transactions (`SELECT ... FOR UPDATE`)** prevent race conditions when two phones try to bind/redeem the same license key at the exact same millisecond. | Firestore transactions are weaker for complex relational joins & multi-collection locks; easier to accidentally misconfigure rules. |
| **Reseller Panel, Key Batches & Reporting** | **First-class SQL** (`GROUP BY reseller`, expired/active counts, HWID reset quotas, revenue ledgers, instant revocation queries). | Painful/expensive aggregation queries; requires denormalized counters & extra Cloud Functions. |
| **Security Boundary** | **Zero direct DB credentials in the APK.** Client only talks to HTTPS API endpoints with TLS pinning; DB schema is invisible to reverse engineers. | Firebase SDKs embed project config in the APK; any weak Security Rule exposes raw collections directly to attackers. |
| **Cost & Scaling** | Scales to zero when idle; predictable compute/storage pricing; high read/write efficiency for heartbeats. | Firestore charges **per document read/write** — frequent 60s–120s client heartbeats across thousands of users can cause steep bills. |
| **Speed to Prototype Login** | Slightly more initial backend code (~200–300 lines TypeScript API). | Very fast built-in Google/Email OAuth UI. |

### Recommended Hybrid Option (If You Want Social Login)
- **Primary Core (95%):** **Neon PostgreSQL** as the single source of truth for `users`, `licenses`, `device_bindings`, `active_sessions`, `resellers`, `hwid_reset_logs`, and `audit_events`, fronted by a lightweight **Cloudflare Workers** (or Node 24) HTTPS API + **Upstash Redis** (optional, for ultra-fast heartbeat rate-limiting).
- **Optional Sign-In:** Only add Firebase Auth if you specifically want "Sign in with Google" — even then, exchange the Firebase ID token at your API server and enforce 100% of license/HWID/session checks inside **Neon PostgreSQL**.

---

## 3. Strict Login, Licensing & Anti-Crack Architecture

To sell the app commercially without leaked keys or shared accounts:

1. **Zero-Trust License + Hardware Binding (HWID):**
   - Derive a stable hardware fingerprint in native C++ (combining Android Keystore hardware-backed key attestation / `SSAID` + `Build.FINGERPRINT` + SoC serial hash, salted server-side) — **never** rely on plain Java `Settings.Secure` alone.
   - First successful login binds `license_id -> hwid_hash` inside a Postgres transaction. Any other device attempting to use that key receives `403 HWID_MISMATCH` and logs an alert.
   - **Controlled HWID Resets:** Allow self-service resets strictly capped (e.g., max `1` reset per `7` days, or admin/reseller approval only).
2. **Single Active Session + Anti-Replay Heartbeat:**
   - `/v1/auth/login` issues a short-lived **Ed25519-signed session lease** (e.g., valid `10` minutes) containing `{license_id, hwid_hash, session_id, tier, exp, nonce}` and immediately invalidates any prior `active_sessions` row for that license (instant kick on account sharing).
   - Client verifies the Ed25519 signature offline using a hardcoded public key in native C++ (`lib*.so`), and refreshes via `/v1/auth/heartbeat` every `3–5` minutes with a monotonic counter (rejects replayed packets).
3. **Server-Delivered Critical Config / Offsets (Anti-Patching):**
   - Do **not** ship static game offsets or feature unlock booleans in plain Java.
   - After `/v1/auth/login` passes, return an **AES-256-GCM encrypted runtime payload** (key derived from session token + server nonce) containing the active game build offsets (`56.36.3` etc.) and feature flags, decrypted directly into native memory. A cracked APK without a valid backend session simply has no offsets to run.
4. **Transport & Client Hardening:**
   - **TLS 1.3 + SPKI Certificate Pinning** inside native C++ (prevents trivial MitM / Charles / HTTP Canary spoofing of `/v1/auth/login`).
   - **Kill-Switch & Version Gate:** Minimum `app_version` enforced server-side so outdated or leaked builds can be disabled instantly without pushing an update.
   - **Reseller & Admin Portal:** Separate web dashboard (Next.js / Cloudflare Pages) talking to the same Neon PostgreSQL database for generating time-limited keys (`1d`, `7d`, `30d`, `Lifetime`), banning leaked keys, viewing HWID conflicts, and tracking reseller credits.

---

## 4. Core Neon PostgreSQL Schema (Prototype DDL)

```sql
CREATE TABLE resellers (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    username        TEXT UNIQUE NOT NULL,
    password_hash   TEXT NOT NULL,          -- Argon2id
    credit_balance  INTEGER NOT NULL DEFAULT 0,
    is_active       BOOLEAN NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE licenses (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    license_key_hash    TEXT UNIQUE NOT NULL, -- HMAC-SHA256 of raw key
    key_prefix          TEXT NOT NULL,        -- e.g. 'APEX-9F4K' for UI/support lookup
    plan_tier           TEXT NOT NULL,        -- 'STANDARD' | 'PRO' | 'ENTERPRISE'
    duration_days       INTEGER NOT NULL,     -- 0 = lifetime
    status              TEXT NOT NULL DEFAULT 'UNUSED', -- UNUSED | ACTIVE | SUSPENDED | REVOKED
    activated_at        TIMESTAMPTZ,
    expires_at          TIMESTAMPTZ,
    bound_hwid_hash     TEXT,
    hwid_resets_used    INTEGER NOT NULL DEFAULT 0,
    last_hwid_reset_at  TIMESTAMPTZ,
    reseller_id         UUID REFERENCES resellers(id),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE active_sessions (
    session_id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    license_id          UUID UNIQUE NOT NULL REFERENCES licenses(id) ON DELETE CASCADE,
    hwid_hash           TEXT NOT NULL,
    monotonic_seq       BIGINT NOT NULL DEFAULT 0,
    app_version         TEXT NOT NULL,
    last_ip             INET,
    last_heartbeat_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at          TIMESTAMPTZ NOT NULL
);

CREATE TABLE audit_events (
    id          BIGSERIAL PRIMARY KEY,
    license_id  UUID REFERENCES licenses(id),
    event_type  TEXT NOT NULL, -- LOGIN_OK | HWID_MISMATCH | REVOKED | RESET_HWID | REPLAY_DETECTED
    hwid_hash   TEXT,
    ip_addr     INET,
    meta        JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_licenses_status_exp ON licenses (status, expires_at);
CREATE INDEX idx_audit_license_time ON audit_events (license_id, created_at DESC);
```

---

## 5. Phased Roadmap (If Promoted from Prototype to Production)

1. **Phase 1 — Backend & Neon DB:** Provision Neon PostgreSQL branch (`dev` + `prod`), deploy Edge API (`/v1/auth/login`, `/v1/auth/heartbeat`, `/v1/auth/hwid-reset`, `/v1/admin/keys`), and build an Ed25519 signing/verification test suite.
2. **Phase 2 — Native Android Auth Client:** Implement JNI/C++ HWID collector, TLS SPKI pinning, Ed25519 lease verifier, and encrypted runtime payload loader.
3. **Phase 3 — New UI Shell & In-Game HUD:** Build the Jetpack Compose / custom dark-obsidian Android launcher (`01_login_license_gate` + `02_launcher_dashboard`) and revamp `InGameStealthUi` into the unified floating HUD (`03_ingame_floating_hud`).
4. **Phase 4 — Reseller & Admin Web Portal:** Key generator, instant revocation, HWID reset approval queue, and telemetry dashboard.
