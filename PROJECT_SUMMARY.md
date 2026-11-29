# PatchPilot — Project Summary

**Version:** 1.9.3
**Status:** GA — commercial licensing active, trial available, iOS app in TestFlight
**Website:** [getpatchpilot.app](https://getpatchpilot.app)

---

## What It Is

PatchPilot is a self-hosted patch management dashboard for Linux, macOS and Windows systems. It monitors update status across your fleet, runs patching via Ansible, and provides a dark-themed web UI with real-time progress streaming. It includes built-in backup/restore, scheduled patching, multi-user RBAC, and one-click application updates.

## Deployment Modes

| Mode | Command | Access |
|------|---------|--------|
| Docker Compose | `./install.sh --docker` | `http://<host>:8080` |
| K3s / Kubernetes | `./install.sh --k3s` | `https://<hostname>` (TLS via cert-manager) |
| Web Installer | `./install.sh --web` | Interactive browser-based setup |

## Technology Stack

| Layer | Technology |
|-------|-----------|
| Web Frontend | HTML5 · Vanilla JS · WebSocket API |
| iOS App | SwiftUI · Swift Charts · URLSessionWebSocketTask · Keychain |
| Backend | Python 3.11 · FastAPI · Uvicorn |
| Database | PostgreSQL 15 (asyncpg) |
| Remote execution | Ansible (inside backend container) |
| Encryption | cryptography (Fernet / AES-256) |
| Web server | Nginx (Alpine) |
| Container runtime | Docker / containerd (k3s) |
| Ingress (k3s) | Traefik v3 |
| TLS (k3s) | cert-manager + Let's Encrypt |
| CI/CD | GitHub Actions · Docker Hub (multi-arch: amd64 + arm64) · Xcode Cloud (TestFlight) |

## Key Features

- **Multi-platform** — Debian/Ubuntu (`apt`), RHEL/CentOS (`dnf`/`yum`), macOS (`brew` + `softwareupdate` + `mas`), Windows (`winget` + PSWindowsUpdate)
- **Native iOS app** — SwiftUI app at `patchpilot/ios/`; dashboard, host list, patch operations with real-time WebSocket progress; Bearer token auth + Keychain storage; TestFlight distribution
- **Package exclusion IDs** — MAS numeric IDs, winget `Package.Id`, and macOS `softwareupdate` labels shown in Pending Packages with one-click copy; paste directly into Settings exclusion fields
- **macOS system update per-label exclusions** — `macos_system_excluded_labels` setting skips specific `softwareupdate` items by prefix while still applying others; patching loop installs each label individually
- **Multi-user RBAC** — Full Admin (app owner, sees all), Admin (own resources only), Viewer (read-only); resource ownership tracked per user
- **Encrypted credentials** — SSH keys and sudo passwords encrypted with Fernet (AES-256) before PostgreSQL storage
- **Saved SSH Keys Library** — store, reuse, upload, set defaults; auto-assigned to new hosts; per-user scoping
- **Real-time patching** — WebSocket streaming of live Ansible output
- **Background checks** — configurable interval (default 5 min) with countdown timer
- **Scheduled patching** — time-based patch windows with per-user ownership
- **In-app updates** — automatic release checking (GitHub + Docker Hub fallback) with one-click updates for both Docker and Kubernetes
- **Debug logging toggle** — runtime-switchable verbose logging via Settings → Advanced (no restart required)
- **Backup & restore** — full application backup with optional encryption key export, retention policy with uninstall backup exclusion
- **Licensing & trial** — 14-day free trial; Freemius-validated license keys bound to the installation, periodic validation (7-day), 30-day grace period; backup/restore gated behind license
- **Setup wizard** — first-run wizard covering admin account, settings, backup storage, and default SSH key
- **In-app uninstall** — web-based uninstaller for both Docker Compose and Kubernetes deployments
- **Control node protection** — detects when a managed host is also running PatchPilot; never auto-reboots it

## Project Structure

```
patchpilot/
├── backend/
│   ├── app.py                  # FastAPI app + startup migrations
│   ├── ansible_runner.py       # Ansible execution + dynamic inventory
│   ├── database.py             # PostgreSQL (asyncpg) client
│   ├── auth.py                 # Session authentication + RBAC roles
│   ├── rbac.py                 # Ownership helpers + permission checks
│   ├── settings_api.py         # Hosts, SSH keys, test connection, general settings
│   ├── setup_api.py            # First-run setup wizard API
│   ├── schedules_api.py        # Scheduled patch windows
│   ├── backup_restore.py       # Backup / restore logic
│   ├── uninstall_api.py        # In-app uninstall (Docker + k8s)
│   ├── update_checker.py       # Release checker + update execution (GitHub + Docker Hub)
│   ├── license.py              # Trial/license management (Freemius integration)
│   ├── encryption_utils.py     # Fernet encrypt/decrypt helpers
│   └── requirements.txt
├── frontend/
│   ├── index.html              # Main dashboard
│   ├── login.html              # Login page
│   ├── setup.html              # First-run setup wizard
│   ├── settings.html           # Settings (hosts, keys, schedules, backup, updates)
│   ├── app.js                  # Dashboard logic + WebSocket client
│   └── styles.css
├── ios/
│   ├── project.yml             # XcodeGen project definition
│   └── PatchPilot/
│       ├── App/                # @main entry, TabView root, ContentView auth gate
│       ├── Models/             # Host, Package, DashboardStats, PatchHistory, User
│       ├── Services/           # APIClient, AuthService, HostService, PatchService, WebSocketService
│       ├── Views/              # Dashboard, Hosts, Patches, Settings screens
│       ├── Components/         # StatusBadge, RebootBadge, FlowLegend
│       └── Utilities/          # Theme.swift, KeychainHelper.swift
├── k8s/
│   ├── install-config.yaml     # ← Edit before k3s install
│   ├── install-k3s.sh          # K3s installer
│   ├── build-push.sh           # Build + push images to Docker Hub
│   └── templates/              # Kubernetes manifest templates (00–09)
├── webinstall/                 # Web-based installer UI
├── scripts/
│   ├── claude-context.sh       # Codebase export for AI sessions
│   └── sanitize-for-public.sh  # Repo sanitization for public release
├── .github/workflows/
│   └── docker-build-push.yml   # CI: multi-arch build + auto GitHub Release
├── Dockerfile                  # Backend image
├── Dockerfile.frontend         # Frontend image (nginx + static files)
├── docker-compose.yml          # Docker Compose deployment
├── docker-compose.developer.yml # Developer override (local builds)
├── nginx.conf                  # Nginx config for Docker Compose mode
├── install.sh                  # Main installer (Docker, K3s, or Web — web wizard default)
├── VERSION                     # Current version string
├── LICENSE                     # Proprietary software license
└── database-schema.sql
```

## Roadmap

- [ ] Windows patching (OS updates + winget app management)
- [ ] iOS / mobile app (or responsive web UI)
- [ ] Email / Slack / webhook notifications on patch completion or failures
- [ ] Prometheus metrics endpoint + Grafana dashboard
- [ ] Package-level selection (patch individual packages, not whole host)
- [ ] Rollback support (revert to previous version — deferred until schema stabilizes)
- [ ] RHEL subscription-manager support
- [ ] Helm chart for easier k3s deployment
- [x] Multi-user RBAC ← completed in v0.11.0
- [x] Debug logging toggle ← completed in v0.11.0
- [x] License & trial system ← completed in v0.11.1
- [x] License validation ← LemonSqueezy in v0.12.0, moved to Freemius in v0.19.0-beta
- [x] Landing page & curl installer ← completed in v0.11.1
- [x] Repo sanitization & proprietary license ← completed in v0.11.1
