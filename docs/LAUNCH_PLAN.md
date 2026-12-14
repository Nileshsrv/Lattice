# Lattice — Launch Plan (audit of 2026-12-14)

An end-to-end review of Lattice as a developer, a scientist, and a first-time
user, with what has been fixed in this pass and what remains, in priority order.

## 1. Where the product stands

**Strong foundations — keep them.**
- A coherent thesis: *AI assists, engines calculate*, provenance on every number,
  scientific guards rendered next to results. This is rare and defensible.
- 8 tools with physics validation suites (54 tests, all passing), CODATA constants
  enforced by a test, immutable content-addressed data, versioned report exports
  with SHA-256 manifests.
- A working vertical slice: project → dataset → run → compare → notebook → report
  (HTML/PDF), with roles, comments, review states and presence.

**What stopped it from being deployable (all fixed in this pass, see §3).**
- No production packaging: the SPA and API ran as two dev servers; nothing served
  `frontend/dist`.
- Session cookie not `Secure`; no CSRF origin check; no login/register rate limit;
  registration open to the whole internet with no way to close it.
- No security headers; the report viewer serves stored HTML on the app origin.
- Schema managed by `create_all` with Alembic unused at boot.
- No container, no health check that touches the DB, no backup story.

## 2. Scientific review

### Finding S-1 (fixed): blackbody fit was biased by absorption lines
The flagship demo — the project's own synthetic star, true T = 5772 K — returned
**5760.0 ± 4.0 K**, a **−3.0σ** miss. Cause: absorption lines were fit as if they
were symmetric noise ("Spectral lines are treated as noise" in the assumptions),
which pulls the continuum down on the blue side and cools the fit. The P1-6 test
did not catch it because it uses line-free spectra and a 4σ tolerance.

Reproduced independently (scipy `curve_fit`, same model):

| Method | T (K) | bias |
|---|---|---|
| all points (v0.1.0) | 5760.0 ± 4.0 | −3.0σ |
| blind asymmetric 3·MAD clip | 5771.9 ± 1.7 | −0.1σ |
| oracle mask of known lines | 5772.5 ± 1.7 | +0.3σ |

Fix shipped as `stellar.blackbody_fit@0.2.0`: iterative one-sided σ-clipping
of absorption outliers (`absorption_clip_sigma`, default 3, 0 disables), with
the number of masked points reported as `n_clipped` and the method recorded in
provenance. Old runs keep their 0.1.0 version and results (no mutation).

**The first version of the fix was itself wrong, and the real-data test caught it.**
On the real CALSPEC solar spectrum (350–850 nm) unguarded clipping removed 110 of
390 points and moved T from 5588 K to **6164 K while shrinking the error bar** —
more confident and more wrong. The solar optical continuum is line-blanketed, not
a blackbody, so residuals are one-sided everywhere and clipping "explains away"
the model mismatch. The shipped version therefore abandons clipping when it would
remove more than 10% of points, keeps the unclipped fit, and raises an explicit
model-mismatch warning.

| Spectrum | v0.1.0 | v0.2.0 |
|---|---|---|
| synthetic, truth 5772 K (4 noise seeds) | −3.0σ to −3.7σ | within ±1.0σ |
| real Sun (CALSPEC, 350–850 nm), T_eff 5772 K | 5588 ± 31 K, silent | 5588 ± 31 K + mismatch warning |

New tests: line-bearing synthetic spectra must be recovered within 2σ; the real
solar spectrum must trigger the mismatch warning and clip nothing.

### Further scientific work (recommended, not yet done)
- **S-2 Honest uncertainty.** `curve_fit` without `sigma` rescales the covariance
  by the residual variance — fine for white noise, optimistic for correlated
  residuals. Add a residual block-bootstrap option and report both.
- **S-3 Significant figures.** UI shows `5760.0232 ± 3.96` and `n_points 1361.0000`.
  Round values to the uncertainty (5760 ± 4 K) and render integer outputs as
  integers. (Partially fixed: values are now rounded to the uncertainty.)
- **S-4 Goodness of fit.** Report reduced χ² when uncertainties are supplied, and
  a residual-structure test (runs test / Durbin–Watson) as a `check`.
- **S-5 Real-data benchmark.** The CALSPEC solar spectrum is in `sample_data/`;
  add it as a regression anchor with the published T_eff and a documented
  tolerance, since stellar continua are not blackbodies (expect several % bias —
  surfacing that *is* the educational value).

## 3. Shipped in this pass

| Area | Change |
|---|---|
| Packaging | Multi-stage `Dockerfile` (Node build → Python runtime with Chromium for PDF); FastAPI serves the built SPA from the same origin. |
| Config | All production settings via env vars (`LATTICE_ENV`, `LATTICE_DATA_DIR`, `LATTICE_PUBLIC_ORIGIN`, `LATTICE_SIGNUP_CODE`, `LATTICE_ALLOW_SIGNUP`). `.env.example` documents them. |
| Auth security | `Secure` cookies in production; Origin/Referer check on state-changing requests; per-IP rate limits on login/register; optional invite code for sign-up. |
| Headers | CSP, `X-Content-Type-Options`, `Referrer-Policy`, `X-Frame-Options`, HSTS (production). Report HTML gets its own sandboxing CSP. |
| Data | Alembic upgrade runs at boot (existing `create_all` databases are stamped once); `/api/health` checks the DB and object store. |
| Ops | `docker-compose.yml` with Caddy for automatic HTTPS on any VPS; `scripts/backup.sh` (consistent SQLite online backup + object store). |
| Science | S-1 fix above; values rounded to their uncertainty in the run view. |

## 4. Deployment architecture

ola.cv is the **.cv registry and DNS** — it does not host applications. The
deployment is therefore: one container on a host with a persistent disk, and DNS
records at ola.cv pointing the domain at it.

```
 browser ──HTTPS──> Caddy (TLS via Let's Encrypt) ──> lattice container :8000
                                                        ├─ FastAPI + built SPA
                                                        ├─ compute worker subprocess
                                                        └─ /data  (SQLite + objects, persistent volume)
```

Constraints that drive the host choice: **one process** (in-memory presence hub
and run orchestrator), **persistent disk** (SQLite + object store), **WebSockets**,
and **~1.5 GB RAM** headroom for compute and Chromium.

| Host | Fit | Notes |
|---|---|---|
| **Oracle Cloud Always Free (Ampere A1 ARM)** — recommended free option | Best free | Free VM with persistent disk; card needed for identity check only. Reported cut to 2 OCPU / 12 GB in June 2026, still ample. Open 80/443 in the VCN security list; the installer handles the instance's iptables. |
| Small paid VPS (Hetzner CX22 / DigitalOcean) | Best paid | ~€4–6/month, simplest setup. |
| Fly.io | Good | 1 machine + 1 volume; `fly.toml` easy to add. Paid. |
| Render / Railway | OK | Need a paid persistent disk; free tiers sleep and lose disk. |
| Vercel / Netlify / GitHub Pages | No | Static/serverless only; cannot run the compute worker or keep SQLite. |

### DNS at ola.cv — use a subdomain
`nileshsrv.cv`, `www` and `solkrit` already point at Vercel-hosted sites, so
Lattice goes on its own subdomain and nothing existing changes:

- `A    lattice    <server IPv4>`   (add `AAAA lattice <IPv6>` if the server has one)

### Install on the server (one command, fresh Ubuntu/Debian VPS, as root)
```sh
curl -fsSL https://raw.githubusercontent.com/Nileshsrv/Lattice/main/deploy/install.sh \
  | sudo sh -s -- lattice.nileshsrv.cv you@example.com
```
It installs Docker, adds swap on small machines, clones the repo, writes `.env`
with a random invite code, opens ports 80/443 if `ufw` is active, builds and
starts the stack, and prints the server IP and invite code. Caddy obtains the
HTTPS certificate once the DNS record resolves (ola.cv says 6–24 h to activate;
often much faster). Re-run the same command to update.

## 5. Roadmap to "a real success"

**Phase 1 — Public beta (2–3 weeks).**
Email-verified accounts and password reset (needs an SMTP provider); an account
settings page; a guided first-run ("Analyse a star in 3 minutes") seeded from
`sample_data/`; error monitoring (Sentry); nightly off-site backups; privacy
policy and terms; choose a license (AGPL-3.0 if you want improvements to stay open,
Apache-2.0 for adoption).

**Phase 2 — Researcher value (1–2 months).**
S-2…S-5 above; CSV + FITS ingest (astronomers live in FITS); notebook export to
Jupyter; DOI-ready report export (Zenodo deposit); LLM-backed assistant behind the
existing approve-execute boundary (Claude via the Anthropic API, tools exposed as
the existing contracts — the boundary is already the right shape).

**Phase 3 — Growth.**
Postgres + S3 object store (the seams already exist); CRDT co-editing; a
classroom mode (instructor projects, assignment templates — physics teaching is
the most reachable first market); public read-only project pages for sharing
reproducible results.

**Who to win first.** Undergraduate physics labs and their instructors: the tools
(Compton, tunnelling, blackbody, regression) map directly to lab curricula, the
guards teach scientific honesty, and the report export replaces the lab write-up.
Measure: projects with ≥1 report export per week, and returning users per course.
