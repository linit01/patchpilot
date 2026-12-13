# Changelog

All notable changes to PatchPilot will be documented in this file.

---

## [1.9.5] — 2026-12-13

### Changed
- **A host that briefly stops answering no longer flips straight to Unreachable.** A laptop that sleeps between checks drops off the network, and its next check fails with "No route to host"; the dashboard used to turn red until the check after that found it again. Now a host keeps its last known status, update count and packages until it has been failing for the grace period, and the alerts panel shows a warning ("last check did not complete") with the reason instead of an error. Hosts that are new or have never completed a check are still shown as unreachable at once.

### Added
- **`unreachable_grace_seconds` setting** (default 600 = 10 min; 0 turns the grace period off; env `UNREACHABLE_GRACE_SECONDS`).

---

## [1.9.4] — 2026-12-12

### Security
- **click bumped to 8.3.3** (from 8.3.1) for CVE-2026-7246, a command injection through an unsanitized filename in `click.edit()`. The Click project disputes the CVE, and PatchPilot never calls `click.edit()`; click is only pulled in by uvicorn. The bump clears scanner alerts.

---

## [1.9.3] — 2026-11-18

### Fixed
- **A slow check no longer marks hosts unreachable or throws away the whole run.** Slow update scans are now bounded (`apt-get update` 60s, `apt list` 30s, macOS `softwareupdate -l` 120s, each Ansible task 240s), and each host reports when its scan is done. When a run reaches its time limit, PatchPilot saves results for every host that finished; hosts still scanning keep their last known status and packages instead of being wiped.

### Added
- **`check_timeout_seconds` setting** (default 600 = 10 min, minimum 60; env `CHECK_TIMEOUT_SECONDS`) — the wall-clock limit for one fleet check run. Raise it for large fleets or slow hosts.

---

## [1.9.2] — 2026-11-14

### Changed
- **Backend limits raised to 1 CPU / 1Gi** (from 500m / 512Mi; requests unchanged at 100m / 256Mi, so scheduling is unaffected). A production install had already been raised to this by hand, which the installer would have reset on a re-run. In-app updates raise existing installs still on the old default; installs raised further by hand keep their values.

### Fixed
- **`install-k3s.sh` ignored the whole config file when PyYAML was not installed** — e.g. Homebrew Python on macOS. Its fallback parser flattened the YAML, so every nested key (`patchpilot.network.hostname`, `…tls.enabled`, `…storage.type`, …) silently came back as the installer default: TLS settings, ClusterIssuer, storage type and NFS server were all replaced by defaults with no warning. The reader is now `k8s/yaml_get.py`, which parses nested keys with or without PyYAML (tests check it against PyYAML for every key the installer reads), and the installer stops if the config cannot be read instead of falling back to defaults.
- **The installer asked for Let's Encrypt / Cloudflare emails even with `certManager.createClusterIssuer: false`.** They are only used in a ClusterIssuer the installer creates; with an existing issuer it no longer asks, and instead warns when the named ClusterIssuer does not exist (cert-manager then cannot issue, and Traefik serves its default certificate).

- **`--dry-run` still wrote to the cluster.** It created the namespace and the image pull secret before generating manifests; it now applies nothing.

### Added
- **Per-site configs** — `k8s/install-config.<site>.yaml` is git-ignored, for `./k8s/install-k3s.sh --config k8s/install-config.<site>.yaml`.

---

## [1.9.1] — 2026-11-14

### Changed
- **Settings → Updates shows what an update will apply inside Version Status** ("images and Kubernetes manifests", or "image tags only" with the reason) instead of at the bottom of Update Settings, where it was easy to miss. Also the first release delivered through the 1.9.0 manifest updater.

---

## [1.9.0] — 2026-11-14

### Added
- **In-app updates apply Kubernetes manifest changes, not just image tags.** The updater ran `kubectl set image` on the backend, frontend and `seed-ansible` containers and patched `APP_VERSION`, nothing else — so any other change to the templates never reached an install updated in-app. Surfaced by the busybox 1.36 → 1.38 bump in 1.8.5: an install updated in-app kept `wait-for-postgres` on 1.36. Updates now run a `patchpilot-update` Job from the new backend image, which carries its release's `03-postgres`, `04-backend` and `05-frontend` templates (`backend/manifest_updater.py`). It renders them with the settings the installer saves in the new `patchpilot-install-values` ConfigMap, refuses a Postgres major-version change, an unsaved setting or any kind beyond Deployment/Service/ConfigMap, never lowers a running container's CPU/memory requests or limits, dry-runs server-side, applies, and waits for all three rollouts. Settings → Updates shows which kind of update will run and, for a refused or failed update, why. See KUBERNETES.md → In-app updates.
- **Existing installs need one `install-k3s.sh` run** on 1.9.0+ to save their settings and pick up the updater's wider Role (Deployments/Services/ConfigMaps create+patch, `pods/log` get). Until then updates stay image-only, as before, and Settings says so.

### Fixed
- **`k8s/templates/04-backend.yaml` still used `busybox:1.36`** (1.8.5 updated `deployment.yaml` and the uninstall Job in `install-k3s.sh` only); the uninstall Job in `backend/uninstall_api.py` too. Both now 1.38.
- **`PATCHPILOT_LICENSE_PROVIDER` / `PATCHPILOT_FREEMIUS_PRODUCT_ID` were rendered as literal `${PP_LICENSE_PROVIDER:-freemius}` / `${PP_FREEMIUS_PRODUCT_ID:-28811}`.** envsubst does not expand `:-` defaults. The backend fell back to its defaults with a warning, so licensing worked; the template now uses plain `${PP_…}`, which the installer already defaults.
- **The updater ignored a custom namespace.** It read `PP_NAMESPACE`, which the backend Deployment never sets (it sets `PATCHPILOT_NAMESPACE`), so it always targeted `patchpilot`.
- **The update progress screen gave up after ~3 minutes and could not show a failure.** It now follows `/api/updates/progress`, stops with the reason when an update fails or is refused, and waits up to 15 minutes (the update Job's deadline).

---

## [1.8.1] — 2026-09-15

### Security
- **Stored XSS in the dashboard, injectable by any managed host.** `frontend/app.js` interpolated server data straight into `innerHTML` across 23 sites. Package names, versions and update types are stored verbatim from a managed host's package manager; `os_family`, `os_type` and `ip_address` come from its Ansible facts. So a compromised managed host — or a malicious package name in any repo it trusts — could execute script in the operator's authenticated dashboard session, which can start fleet-wide patch runs and reach the endpoints that handle SSH credentials. Managed host to fleet admin. Affected the host table, both package views, host detail, patch history, the activity chart and legend, activity pills (schedule names), the owner filter, the patch modals and the host-detail error path; all now pass through `escapeHtml`. **1.8.0 widened this**: it put remote `setup`-failure text into the alert message, which was the one unescaped field adjacent to an already-escaped `a.detail`.
- **Five inline event handlers rewritten, where escaping is not a fix.** `onclick="fn('${value}')"` cannot be secured by HTML-escaping: an inline handler's attribute is HTML-decoded *before* it is compiled as JavaScript, so `&#39;` decodes back to `'` and still closes the string. The host-row checkbox, the Details button, both package-ID copy controls and the reboot-alert dismiss button now carry their values in `data-*` attributes, read back via `dataset` and dispatched by delegated listeners in `initDelegatedHandlers()`, where the value is never parsed as code.
- **`escapeHtml` did not escape `'`.** It covered `&  <  >  "` only, so it read safer than it was. Fixed.

### Fixed
- **A slow check marked a healthy host unreachable and deleted its package rows.** `run_check` kills `ansible-playbook` at a hardcoded 300s and returns no parsed hosts; the "unchecked hosts" fallback in `app.py` then wrote `status='unreachable'`, `total_updates=0` and deleted the host's `packages` and `duplicate_apps` rows — for a single-host check, exactly one host, which is why one Mac could go red while the other seven hosts stayed green. `softwareupdate -l` on a Mac mid-update cycle can consume most of that 300s by itself. Observed on a macOS host, which went red on the dashboard and in the iOS app and then green again on its own. The status claim was the visible half; the deletes were worse, because inside a patch window `total_updates <= 0` made the host look *resolved* to the retry logic while `status='unreachable'` made it skippable — so a slow check could quietly cause a host to miss its patch window. A host missing from Ansible output now records only a reason via the new `record_check_incomplete()`; status, `total_updates`, `reboot_required`, `last_checked` and all package rows are left untouched, and a completed check clears the reason. Note the deliberate trade: a host the run never reported on keeps its last known status rather than being asserted down.

### Added
- **Incomplete checks are surfaced instead of silently mislabelled.** `/api/alerts` and the dashboard alert count now also match `check_fail_reason IS NOT NULL`, emitting a `warning`-severity `check_incomplete` alert ("last check did not complete") independently of the unreachable and reboot alerts, so a host that also needs a reboot keeps that alert too.
- **`check_fail_hint` on `/api/hosts` and `/api/hosts/{hostname}`**, derived server-side from the same `_check_failure_hint()` the alerts use, so clients don't each re-implement the pattern matching and drift.
- **iOS host detail shows why a check failed** — a "Check Failed" card with the reason, the remediation in selectable text (so `sudo xcodebuild -license accept` can be copied off the phone) and "Failing since", rendered only when a reason is present. The hosts endpoints already returned `check_fail_reason` via `SELECT *`; the app simply wasn't decoding it.

`node --check` clean on `app.js`; `py_compile` clean on `app.py` and `database.py`; the iOS app builds for the simulator. All 57 remaining interpolations in markup lines were reviewed and are computed numbers, formatted dates, colour constants, literal ternaries, regex-sanitised element ids, or pre-built fragments whose leaves are now escaped. Not yet exercised in a browser: the five rewired controls need a click-through after deploy, since delegation can break behaviour in a way escaping cannot.

---

## [1.8.0] — 2026-09-15

### Fixed
- **Hosts that were reachable were reported "unreachable".** `check-os-updates.yml` derived `host_reachable` from `setup_result is not failed and setup_result is not unreachable`, collapsing two genuinely different failures into one status — and both are erased from the PLAY RECAP, because `ignore_unreachable` and `ignore_errors` each convert their task into `ok`+`ignored`, so the recap prints `unreachable=0 failed=0` either way. Surfaced on a macOS host (intermittently another Mac): an Xcode update left the licence unaccepted, so `/usr/bin/python3` exited non-zero, `setup` FAILED over a completely healthy SSH connection, and the host showed as unreachable. Every signal that normally localises this pointed the wrong way — the Settings connection test runs `hostname`, needs no Python, and stayed green; `ssh` from the backend pod worked; and the RECAP counters read clean. Note `/usr/bin/python3` is what Ansible's `auto_silent` discovery picks over a non-interactive SSH session, *not* the Homebrew `python3` on the operator's interactive PATH, so checking the interpreter by hand in a login shell proves nothing. The status token stays `unreachable` (stats counters, badges, patch guards and retry logic all key off it); the distinction now lives in the reason.
- **Ansible's own failure lines never reached container stdout.** They were emitted through `logger.debug`, and the root logger's only handler is the in-memory ring buffer behind `/api/backend-logs` — so `fatal: ... UNREACHABLE!` was invisible in `kubectl logs` at any log level, and only reachable through the in-app console with debug mode on. `run_check` now prints `UNREACHABLE!` / `FAILED!` / `fatal:` lines directly.

### Added
- **Check failures record why.** The playbook's `HOSTSTATUS` marker gained a third field carrying the sanitised `setup` message, prefixed `SSH unreachable:` or `Fact gathering failed:` so the two causes are distinguishable at a glance. The parser stores it, `upsert_host` persists it to `check_fail_reason` / `check_fail_at` (added by `ensure_hosts_columns`, so existing installs migrate on boot), and it clears automatically on the next successful check. `check_fail_at` holds the first failure in a run of consecutive failures, not the latest, so "failing since" is meaningful.
- **Dashboard alerts name the fix for recurring macOS causes.** `/api/alerts` now reads `Host x check failed — <reason>` instead of `Host x is unreachable`, and appends the remediation for known patterns: an unaccepted Xcode licence (`sudo xcodebuild -license accept`), an invalid active developer path (`xcode-select --install`), and publickey rejection. Alerts also carry `reason`, `hint` and `failing_since` fields for the UI.

The marker's reason field is optional in the parser, so a `/ansible` PVC still holding an older playbook keeps working. `check-os-updates.yml --syntax-check` clean; the `HOSTSTATUS` regex was tested against the new format, the old format, an escaped-newline reason, and a publickey rejection.

---

## [1.7.6] — 2026-07-23

### Security
- **Bumped `ansible-core` 2.19.6 → 2.19.11** to clear CVE-2026-11332 / GHSA-w8p5-mx5w-cpqj (high): an argument injection in `ansible-galaxy role install` that can lead to arbitrary code execution (vulnerable range `>= 2.19.0b1, < 2.19.11`). **PatchPilot's exposure was effectively nil** — it never runs `ansible-galaxy role install`; the only galaxy invocation in the repo is `ansible-galaxy collection install ansible.windows` at Docker build time (a different subcommand, with a hardcoded trusted argument), and the runtime path is `ansible-playbook` via `ansible_runner.py` with no role installs or `requirements.yml`. Cleared for hygiene. The bump stays within the 2.19.x line (patch-level only, no API change against `ansible-runner==2.4.2`); 2.19.11 was released 2026-06-18.

---

## [1.7.5] — 2026-07-23

### Fixed
- **Debian/Ubuntu hosts with no held packages reported "up to date" while updates were pending.** The apt hold-filter added in 1.7.0 used the classic awk `NR==FNR` two-file idiom to subtract `apt-mark showhold` from `apt list --upgradable`. That idiom only works when the first file is non-empty: when a host has **no** `apt-mark hold` entries (the common case), awk reads zero records from `showhold`, so `NR` and `FNR` then advance in lockstep through the entire upgradable list and *every* line matches the first-file (held) branch and is dropped. The result was an empty package list, which the backend parser reconciles to `total_updates = 0` / `up-to-date` — so a host with, say, 39 pending apt updates showed as fully patched. Surfaced on a k3s server reporting up-to-date against a host CLI showing 39. The check task in `check-os-updates.yml` now distinguishes the two inputs by line **shape** (hold lines are bare package names; `apt list` lines always contain a `name/origin` slash) instead of file position, so an empty hold list can no longer swallow the upgradable list. Holds are still filtered correctly when present. The Homebrew pin-filter (1.7.1) was unaffected — it uses a shell `while read` loop that already handles an empty pinned list.
- **Phased updates were undercounted on Ubuntu.** The same task exported `APT_GET_ALWAYS_INCLUDE_PHASED_UPDATES=1` to force phased (percentage-rolled-out) updates into the list, but apt does not read that config key as a bare environment variable, so it was a no-op — on a host with deferred phased updates `apt list --upgradable` would hide them and PatchPilot would undercount versus the login MOTD. Replaced with the option apt actually honors, `-o APT::Get::Always-Include-Phased-Updates=true` on the `apt list` call.

Both fixes are detection-only; the patch path is unchanged. `check-os-updates.yml --syntax-check` clean; the awk was verified against real `apt list --upgradable` output for the empty-holds, held-package, and phased-update cases.

---

## [1.7.2] — 2026-06-05

### Security
- **Bumped `starlette` 0.52.1 → 1.2.1 and `fastapi` 0.129.0 → 0.136.3** to clear CVE-2026-48710 / GHSA-86qp-5c8j-p5mr (medium): starlette ≤ 1.0.0 didn't validate the HTTP `Host` header before reconstructing `request.url`, so a malformed `Host` (containing `/`, `?`, or `#`) could make `request.url.path` differ from the real routed path and bypass path-based authorization that reads `request.url`. The fix is in starlette 1.0.1, which requires lifting FastAPI's `starlette<1.0.0` cap — FastAPI 0.133.0 was the first to allow starlette 1.x, so both were bumped to current stable. **PatchPilot's exposure was effectively nil**: its only middleware is `CORSMiddleware`, and no code reads `request.url`/`request.url.path` for security decisions (auth is dependency-injected via `Depends(get_current_user)`/`require_write` on the ASGI scope), plus it runs behind Traefik/nginx. Cleared for hygiene. Also pinned the new core FastAPI dependency `annotated-doc==0.0.4`. Resolver dry-run is conflict-free (45 pkgs); backend parses. No code change.

---

## [1.7.1] — 2026-06-05

### Fixed
- **Homebrew update detection is now pin-aware** — the macOS counterpart to 1.7.0's apt-hold fix. `brew outdated` reports a pinned formula whenever a newer version exists, but `brew upgrade` refuses to touch it (`Not upgrading N pinned package`), so a formula held with `brew pin` (e.g. `ollama` on Site B's `studio`) showed as forever-pending and kept the host at `updates-available` while every patch run installed nothing. The Homebrew check task in `check-os-updates.yml` now subtracts `brew list --pinned` from `brew outdated --verbose`, so pinning a formula on the host (`brew pin ollama`) hides it from detection *and* matches the patch side, which already skipped it. Per-host, native, no UI needed. Casks can't be pinned, so filtering by formula name is complete. This was the one hold/pin mechanism still missing after 1.7.0 (apt-mark hold, macOS `softwareupdate`/`mas`, and Windows `winget` were already covered).

---

## [1.7.0] — 2026-06-03

Two fixes for scheduled-patch noise, both surfaced on the proxy host running a custom-built Caddy (compiled with the Cloudflare DNS plugin via `xcaddy`): the official Caddy apt repo kept advertising a newer stock build, so PatchPilot flagged Caddy as perpetually "needs update," and the schedule then re-tried that host every minute for the whole window.

### Fixed
- **apt update detection is now hold-aware.** `apt list --upgradable` *still lists* packages pinned with `apt-mark hold`, so a held package (the standard Debian way to say "I manage this manually" — e.g. a custom-compiled binary) was reported as forever-pending and never cleared. The Debian/Ubuntu check task in `check-os-updates.yml` now subtracts `apt-mark showhold` from the upgradable list, so holding a package on the host (`sudo apt-mark hold caddy`) hides it from detection *and* from patching. Per-host, native, no UI needed. `apt upgrade` already skips holds, so the patch side was already correct. (Detection-only mirrors of this already existed for macOS `softwareupdate`/`mas` and Windows `winget`; apt had none.)

### Added
- **Per-window patch-attempt cap (`max_patch_attempts`, default 3).** The scheduler re-evaluates every 60 seconds, so a host that can't finish patching — a held/kept-back package, a failing update, or an unreachable host — was retried every minute for the entire window, generating constant churn and log noise. Each host now carries a per-window attempt counter (`patch_schedules.patch_attempts`, a `{host_id: attempts}` JSONB map, cleared when the window closes alongside `retry_host_ids`). After `max_patch_attempts` runs that install nothing, the host is left alone until the next scheduled window and an **error alert** is raised ("Scheduled patch failed on *host* — patch did not complete after N attempts"). A run that actually installs packages resets the host's counter and clears the alert; a host whose updates clear (e.g. once a held package is filtered out) is reset automatically. The cap is global, set in **Settings → General → Max Patch Attempts Per Window**, and stored in `hosts.patch_fail_at` / `hosts.patch_fail_reason` for the alert.

Both changes are additive: `patch_attempts` on `patch_schedules` and `patch_fail_at`/`patch_fail_reason` on `hosts` are added at startup (`ADD COLUMN IF NOT EXISTS`) and reflected in `database-schema.sql`. `check-os-updates.yml --syntax-check` clean (awk hold-filter verified against the exact remote bash script); `backend/app.py` parses; `settings.html` inline JS passes `node --check`. No change to the patch path. `settings.html` rides the frontend image rebuild.

---

## [1.6.1] — 2026-06-02

### Security
- **Bumped `paramiko` 4.0.0 → 5.0.0** to clear CVE-2026-44405 / GHSA-r374-rxx8-8654 (low): paramiko ≤ 4.0.0 permitted the weak SHA-1 RSA signature algorithm in `rsakey.py`. The fix landed in 5.0.0 (vulnerable range is `<= 4.0.0`). PatchPilot's exposure was small — real patching runs over the OpenSSH binary via Ansible, not paramiko; paramiko's only network-facing use is the password-auth SSH connection test in `settings_api.py` (the other uses are local private-key parsing). Backend runs Python 3.11 (satisfies 5.0.0's `>=3.9`) and only uses stable paramiko APIs (`SSHClient`, `AutoAddPolicy`, `Ed25519Key`/`RSAKey`/`ECDSAKey`, `from_private_key`), so the major bump is drop-in. No code change.

---

## [1.6.0] — 2026-06-02

Duplicate-app detection for macOS hosts. Surfaced on a Site B Mac (`studio`) where PatchPilot reported it had updated Microsoft Word and PowerPoint, yet a rescan kept showing the same two apps as pending. The cause: two copies of each app (same `CFBundleIdentifier`) existed — the current one at `/Applications/Microsoft Word.app` and a stale `16.109.1` duplicate under `/Applications/MS Office Apps/`. `mas` upgraded one copy while the other kept the old version, so every scan re-flagged it. The "Multiple installations of … exist" warning was buried in raw Ansible output and undiagnosable from the UI.

### Added
- **Duplicate macOS app detection during every scan.** A new check task groups every `.app` under `/Applications` by `CFBundleIdentifier` and reports any bundle id that resolves to two or more paths. Results are stored per host in a new `duplicate_apps` table (cleared and repopulated each scan, like packages), so a host that no longer has duplicates drops its alerts automatically.
- **A `duplicate_app` alert per duplicated app, per host, including the full paths.** Shown in the Alerts modal with each copy's location (`/Applications/Microsoft Word.app`, `/Applications/MS Office Apps/Microsoft Word.app`, …) so the redundant copy can be found and removed without reading Ansible logs. Counts toward the sidebar alert badge and is role/ownership-scoped like the existing unreachable / reboot / macOS-system-update alerts.

Detection is read-only (world-readable `Info.plist`, no `sudo`), `bash` 3.2 safe, and prunes inside `.app` bundles so nested helper apps aren't scanned. No DB migration beyond the additive `duplicate_apps` table (created at startup). `check-os-updates.yml` `--syntax-check` clean; backend parses; `app.js` passes `node --check`; awk grouping and the `DUPAPP:` parser verified offline.

---

## [1.5.3] — 2026-06-01

Installer/onboarding UX + docs polish — turns four gotchas surfaced during a Site B (internal-CA, macOS deploy host) rollout into upfront guidance.

### Fixed
- **Web installer banner showed `<this-host-ip>` on macOS.** The remote-access line used Linux-only `hostname -I`, which returns nothing on macOS. Now uses the cross-platform `docker_access_host()` helper (`ipconfig getifaddr` on macOS) so the banner shows the real LAN IP.

### Added
- **macOS firewall preflight in `install.sh`.** When the macOS Application Firewall is on, it silently blocks incoming connections to the wizard's Python (loopback is exempt), so remote access to `:9090` fails while localhost works. The launcher now detects this and prints the exact `socketfilterfw --setglobalstate off/on` commands instead of leaving the operator guessing.
- **NFS-backups node prerequisite, surfaced up front.** Selecting NFS backups now warns (and KUBERNETES.md documents) that every k3s node needs the NFS client (`nfs-common` / `nfs-utils`), or the backups volume fails to mount with `bad option … you might need a /sbin/mount.<type> helper program`.
- **Internal-CA / self-signed host-onboarding guidance.** The Add Host screen (Linux/macOS/Windows) now has a "HTTPS with an internal CA or self-signed cert?" note: hosts must trust the root CA or the onboarding `curl`/`irm` fails with `unable to get local issuer certificate`, with per-OS trust-store commands and the `-k` one-off caveat.

---

## [1.5.2] — 2026-06-01

### Fixed
- **Uninstall left orphaned postgres/ansible volumes behind on a Retain StorageClass.** Both uninstall paths (the in-app UI via `uninstall_api.py` and the CLI `install-k3s.sh --uninstall`) only reaped PVs that were named `patchpilot-*` *and* had a `Delete` reclaim policy. Dynamically-provisioned volumes are named `pvc-<uuid>`, and on a shared `Retain` StorageClass (e.g. an `app-data` SC) they kept a `Retain` policy — so both filters skipped them, leaving the postgres (5Gi) and ansible (1Gi) PVs `Released` with their data stranded on the node after the namespace was gone. Both paths now target these volumes by **claimRef** (`patchpilot-postgres-data` / `patchpilot-ansible-data`), and for dynamic PVs flip `Retain→Delete` so the provisioner removes the PV **and** its backing directory; static hostPath PVs are deleted directly (their dir is wiped by the cleanup Job). `patchpilot-backups` is never touched — it stays `Retain` for restore. Leaving someone's node littered with our volumes after they uninstall isn't acceptable; now uninstall is clean except for the intentionally-preserved backups.

---

## [1.5.1] — 2026-06-01

### Changed
- **Backups no longer write a standalone `_ENCRYPTION_KEY.txt` sidecar.** Now that every archive contains `encryption_key.json` and restore applies it automatically (1.5.0), the loose plaintext key file beside the `.tgz` was redundant noise (and an extra on-disk secret). Each backup is now a single `.tgz`. Deleting an archive still removes any legacy sidecar left by older backups.

---

## [1.5.0] — 2026-06-01

Turnkey backup/restore — a restore on a fresh install now brings everything back (data, encryption key, license) with no CLI steps. Surfaced while migrating a prod k3s install from backup.

### Changed
- **Backups always include the encryption key.** The optional "Include encryption key" checkbox is gone — without the key, a restore on a fresh install silently loses all stored SSH credentials. `_run_backup` now always bundles `encryption_key.json`. The Backup & Restore UI shows a note that the archive is sensitive (it can decrypt all SSH credentials).

### Added
- **Restore re-binds the license automatically.** A restored backup carries the previous install's `license_instance_id`, which fails provider validation on the new install and silently flipped the license to "expired" (the UI then showed a misleading "No Setup"). Restore now drops the stale binding and re-activates the key against the provider, reusing the restored `install_uuid` so no new activation slot is consumed. If the provider is unreachable or rejects (e.g. activation limit), it keeps the key and surfaces a one-click **Activate** in Settings → License (new `POST /api/license/reactivate`, no key re-entry). With no license, the restored `trial_started_at` continues the trial at its original period.
- **License UI handles `expired` / `needs_activation` states** instead of falling through to "No Setup" — shows a re-activate prompt.

### Fixed
- **Restore upload failed with HTTP 413 for archives over 1 MB** — the frontend nginx had no `client_max_body_size` (1 MB default). Set to `1024m` in the k8s ConfigMap template and Docker `nginx.conf`, so the wizard upload works without the curl-to-backend workaround.
- **Dynamic PVCs deadlocked the installer's pre-bind wait** — `wait_for_pvcs` now pre-waits only static-PV-backed PVCs; dynamic (WaitForFirstConsumer) volumes bind when their pod schedules.
- **Fail-fast validation for `rancher.io/local-path` + `Immediate`** — that StorageClass combination can't provision ("no node was specified"); the installer now stops with a clear message to recreate the SC as `WaitForFirstConsumer`.

---

## [1.4.2] — 2026-06-01

### Fixed
- **Install failed with `kubectl apply -f 02-pvs.yaml: no objects passed to apply` when local volumes are dynamic and the backups PV already exists.** With postgres/ansible dynamically provisioned (v1.4.0), `02-pvs.yaml` contains only the static backups PV. On a reinstall where that backups PV already exists (Released, `Retain`), the installer strips it from the manifest to preserve it — leaving a comment-only file that `kubectl apply` rejects. The generation-time "drop empty 02-pvs.yaml" guard ran *before* the strip, so it missed this case. Now the installer re-checks after stripping and drops the file if no PV remains, and the apply loop additionally skips any manifest with no `kind:` object. Surfaced on Site A (`patchpilot.apps.lan`, app-data/local-path postgres + existing NFS backups PV).

---

## [1.4.1] — 2026-06-01

Brings the **web installer** to TLS parity with the CLI. The CLI installer supported three TLS paths (Let's Encrypt, existing ClusterIssuer, bring-your-own secret) but the web wizard only offered Let's Encrypt — an operator with an internal-CA cert-manager had no way to proceed from the wizard.

### Added
- **Web installer TLS "Certificate source" selector.** The Network & TLS step now offers the same three options the CLI supports:
  - **Let's Encrypt** — cert-manager issues a public cert (email + ACME challenge + Cloudflare fields, as before).
  - **Existing cert-manager ClusterIssuer** — point at an existing ClusterIssuer (e.g. an internal root-CA issuer); sets `createClusterIssuer: false`. No Let's Encrypt/Cloudflare needed.
  - **Bring your own cert** — reference a pre-created `kubernetes.io/tls` secret (`tls.mode: byo`).
  The wizard shows only the fields relevant to the chosen source and writes the matching `install-config.yaml`. New `tls_mode` field in the web installer's config model (`webinstall/server.py`) maps to the generated `network.tls.mode`.

### Notes
- The two installers (CLI `install-k3s.sh` and web wizard `webinstall/`) are now at TLS-config parity; the web wizard remains the default install path.

---

## [1.4.0] — 2026-06-01

Adds a bring-your-own-certificate TLS mode for the k3s installer, alongside a batch of installer hardening (v1.3.0–1.3.1) that had shipped via commit history.

### Added
- **Bring-your-own TLS certificate (`network.tls.mode: byo`).** Public ACME CAs (Let's Encrypt) can't validate internal hostnames like `patchpilot.apps.lan` — HTTP-01 needs public reachability on port 80 and DNS-01 needs a public DNS zone, neither of which exists for `.lan`. The new `byo` mode lets you supply your own `kubernetes.io/tls` secret (e.g. a `*.apps.lan` wildcard from an internal CA) and have Traefik serve it directly. In `byo` mode the installer skips cert-manager entirely — no `Certificate`, no `ClusterIssuer`, and no `cert-manager.io/cluster-issuer` annotation on the ingress — while still serving HTTPS with HTTP→HTTPS redirect, HSTS, and an `https://` base URL. A preflight check (`validate_tls_byo`) verifies the secret exists and is the right type, printing the exact `kubectl create secret tls` command if it's missing. Default mode remains `acme` (unchanged Let's Encrypt behaviour). See [KUBERNETES.md → Bring-your-own certificate](KUBERNETES.md#bring-your-own-certificate-byo-tls).
- **True dynamic storage provisioning for local volumes.** Selecting a StorageClass backed by a real dynamic provisioner (e.g. `rancher.io/local-path`) now emits a PVC only — `storageClassName` set, no static PV, no hostPath, no `/app-data`, no node pinning — letting the provisioner create the volume in its own directory. Previously local volumes were always materialised as a static hostPath PV under `/app-data`. Postgres/ansible (and local backups) go dynamic when the SC has a provisioner; NFS backups keep their static, `Retain` PV untouched. Static hostPath remains the fallback for a blank or `no-provisioner` StorageClass.

### Fixed
- **Installer regenerated the DB password and Fernet key on every run.** With a blank `postgres.password`/`app.encryptionKey`, each run minted new values. Postgres only honours `POSTGRES_PASSWORD` on first init, so a re-run against an already-initialised data volume produced `password authentication failed for user "patchpilot"` at backend startup; a regenerated Fernet key also made stored SSH secrets undecryptable. The installer now reads the existing values back out of `patchpilot-secrets` and reuses them, generating fresh ones only when the secret is absent.
- **`envsubst` (gettext) missing on macOS failed late.** Added a preflight check with a macOS `brew install gettext` hint (including the keg-only PATH note) instead of dying at manifest render.
- **StorageClass default `local-data` doesn't exist on stock k3s.** The installer now auto-detects the cluster's default StorageClass (falling back to `local-path`), and StorageClass validation reports all failing volumes at once, labelled by role (postgres/backups/ansible).
- **Dual-stack node IP produced a broken `ssh` cleanup command.** `clean_node_data_dirs`/`do_uninstall` grabbed every `InternalIP` space-separated, yielding `ssh <ipv4> <ipv6> sudo rm -rf …`. A single address (IPv4-preferred) is now selected.

### Notes
- No DB migration, no playbook change, no image change for the TLS/storage logic — it's all install-time manifest generation.
- Removed dead legacy templates `k8s/templates/02-pvcs.yaml` and `02a-pvs.yaml`.

---

## [1.1.4] — 2026-05-15

UX fix following v1.1.0's Linux service-user onboarding work. The schedule form and the ad-hoc Patch Now modal still required a shared SUDO password as if every host were the operator's own user, blocking the no-password-needed Linux/Windows `patchpilot` service-user path that v1.1.0 introduced.

### Fixed
- **"Shared SUDO Password" field on the schedule form is no longer required.** The schedule form ([`frontend/settings.html`](frontend/settings.html)) marked the field with a `*`, set the HTML `required` attribute, and the help text and info banner declared that "all hosts in a schedule must share the same SUDO password" — copy and validation that predate v1.1.0's Linux/Windows `patchpilot` service-user onboarding. Linux and Windows hosts onboarded via the patchpilot bootstrap script get scoped `NOPASSWD: SETENV:` sudoers entries for the host's package manager + reboot/shutdown, so they don't need a sudo password at all. The backend always treated `become_password` as `Optional[str]` ([`schedules_api.py:36`](backend/schedules_api.py#L36)) and the JS submission already serialized empty → `null` ([`settings.html:2217`](frontend/settings.html#L2217)) — only the frontend validation was wrong. Fix drops the `required` attribute and asterisk, rewrites the help text and info banner to call out that the field is needed only when a selected host actually prompts for sudo (typically macOS, where Apple ID / mas tie patching to the operator's account), and removes the dynamic `required = !sched.has_password` setter in the edit-mode handler. Linux-only and Windows-only schedules can now be created and edited with the password field blank
- **"Sudo Password" field in the ad-hoc Patch Now modal is no longer required.** Same root cause and same shape of fix in [`frontend/index.html`](frontend/index.html) (label dropped "(required for Linux hosts)" — backwards from current reality) and [`frontend/app.js`](frontend/app.js) (the `if (!password) { alert(...); return; }` guard in `confirmPatch()` removed). Behavior on a macOS host that genuinely needs a password and doesn't get one is unchanged from before — Ansible surfaces the sudo-prompt error in the patch progress modal, same as if the operator had entered a wrong password

### Notes
- Backend / Pydantic / DB schema unchanged. Pure frontend cleanup
- The platform asymmetry is unchanged and intentional: macOS uses the operator's user (Apple ID / mas constraint), Linux and Windows use the dedicated `patchpilot` service user with NOPASSWD sudoers
- The deactivate-flow fix listed as a v1.1.3 candidate in v1.1.2's "Known limitations" remains deferred

---

## [1.1.3] — 2026-05-14

Operational stability fix. A long-running PatchPilot backend pod was accumulating ssh zombie processes until the host node became unusable.

### Fixed
- **SSH zombie process leak in the backend pod (root cause: no PID-1 reaper).** A diagnostic session on a multi-week PatchPilot deployment found **6954** zombie `ssh` processes all parented to the `uvicorn` server (PID 1 in the container), driving the 15-minute load average to **432** and consuming **3.9 GB** of swap on the k3s node. Two factors combined to produce the leak. (1) `Dockerfile`'s final `CMD` launched `uvicorn` directly with no init wrapper, making uvicorn PID 1 in the container. uvicorn does not install a `SIGCHLD` handler or call `waitpid()` on orphans, so it cannot reap children that get reparented to it (which is what PID 1 is supposed to do). (2) `backend/ansible_runner.py` enables Ansible's SSH multiplexing (`ControlMaster=auto -o ControlPath=/tmp/ansible-cm-%C -o ControlPersist=60s`) for performance — this forks a backgrounded session-leader `ssh` master per fleet host on every check/patch run. The masters outlive `ansible-playbook` by up to 60s by design (that's the point of `ControlPersist`), so when `ansible-playbook` exits cleanly (correctly reaped via `process.communicate()` / `process.wait()`), the orphaned ssh masters reparent to PID 1 (uvicorn). When they finally exit on the ControlPersist timeout, uvicorn never calls `waitpid()` on them and they become permanent `Zs` (zombie + session leader — note the **session leader** flag matches `ssh`'s `setsid()` exactly, confirming the path). Every check/patch run leaks roughly one ssh per host; over weeks of normal operation across a fleet, the count climbs into the thousands. Fix: bake `tini` into the backend image as `ENTRYPOINT` (`/usr/bin/tini --`). `tini` is the de-facto PID-1 init for containers (~24 KB, exactly what `docker run --init` uses); it installs a `SIGCHLD` handler that reaps zombies and forwards signals to uvicorn unchanged. Application behavior, signal handling on pod shutdown, exit codes, healthchecks, and the in-app self-update flow are all unchanged. Considered and rejected: disabling Ansible's `ControlMaster` (real performance cost on multi-task playbooks) and writing a Python-side `SIGCHLD` handler in `app.py` (fragile reinvention of `tini`).

### Notes
- The fix is purely on PatchPilot's backend image. Fleet hosts being patched (macOS / Windows / Linux) and the iOS client app are not affected by this bug — they don't run the backend
- Existing deployments continue to leak until they pick up the new image. After self-updating to v1.1.3 the pod restarts on the new entrypoint and starts at zero zombies. Verify on the k3s host with `ps -eo stat | grep "^Z" | wc -l` over the following day; expect zero or single-digit transient
- The deactivate-flow fix listed as a v1.1.3 candidate in v1.1.2's "Known limitations" is deferred — this release ships the operational-stability fix instead. Operators who need to free a Freemius slot continue to use the Freemius developer dashboard's Installs tab as a workaround

---

## [1.1.2] — 2026-05-08

### Changed
- **Default `imagePullPolicy` flipped from `Always` to `IfNotPresent`.** PatchPilot's deployment uses immutable versioned image tags (`backend-1.x.x`, `frontend-1.x.x`), so `Always` provided no benefit and two real downsides: every pod restart re-pulled identical layers from Docker Hub (wasted bandwidth, slower restarts), and any pod restart after an old tag had been deleted from the registry would land in `ImagePullBackOff` even though k3s had the image cached locally. `IfNotPresent` uses the local cache for known tags and only pulls when the tag actually changes (which is exactly what PatchPilot's in-app self-update does — it sets a new tag, k3s pulls the new tag, done). Operators chasing a mutable `:latest`-style tag can override via `patchpilot.image.pullPolicy: Always` in install-config.yaml. Affected files: `install-k3s.sh` default, `install-config.yaml.example` documented default, `webinstall/server.py` Pydantic default, `k8s/deployment.yaml` (3 occurrences in the rendered manifest)

### Fixed
- **Activated license no longer flips to `expired` ~60s after a successful activation.** Two layers to this. (1) `freemius.py`'s `validate()` re-issues `activate.json` with the same `(uid, license_key)` on the assumption that Freemius treats it as idempotent and returns the existing install state — confirmed-against-the-live-API to be **false**. Freemius treats the repeat call as a *new* activation attempt, which trips the per-license quota and returns HTTP 400 with `code: license_utilized`. (2) `periodic_license_check` in `license.py` was treating *any* 4xx as an "authoritative reject" and immediately flipping `license_status` to `expired`, bypassing the 30-day grace period. The combination of (1) and (2) meant: every PP install activated, then ~60s later (when the periodic-check loop's startup sleep elapsed) the validate-via-activate.json call returned `license_utilized`, and the periodic check obediently flipped the locally-stored status to `expired` — losing the activation in the UI even though Freemius still held the slot. The provider now treats `license_utilized` as a *positive* signal (the license is real, has active installs, and our locally-stored `instance_id` is one of them; without bearer-auth we can't query install ownership directly, so we trust local state) and returns `ok=True, status=active`. The periodic check no longer trips the false flip
- **Slot leak from the same bug.** Each retry of an "activated then disappeared" license burned another Freemius activation slot, because the activate path consumed slots in Freemius while PP's UI showed no license. Resolved by (a) the validate fix above (no more spurious flips), and (b) for affected installs: deactivate the orphaned slot via the Freemius developer dashboard's Installs tab (PP's own deactivate path is also broken pending v1.1.3 — see below)

### Known limitations (v1.1.3 candidates)
- **Deactivate via PatchPilot UI does not actually free the Freemius slot.** Freemius's `deactivate.json` requires `install_id`, which v1.1.x doesn't capture during activation (we stored only the normalized `uid` as `instance_id` and discarded Freemius's `install_id` after logging it). v1.1.3 will store `install_id` during activate so subsequent deactivates flow end-to-end. Until then, operators who need to free a slot must do so from the Freemius developer dashboard

---

## [1.1.1] — 2026-05-08

### Fixed
- **Freemius activation finally clears the required-field cascade.** v1.0.4 sent `email` as the field name, but Freemius's activate endpoint requires the field to be named `user_email` (note the field-name inconsistency on Freemius's side: `first_name` and `last_name` are without the `user_` prefix, but `user_email` requires it). My earlier API probes used a deliberately-malformed test key that short-circuited validation at "Invalid license key" before the email check ran, so the mismatch went unnoticed across v1.0.3 / v1.0.4. The provider now sends the correct field name in both `activate()` and `validate()`. Per Freemius's documentation the required fields for the no-auth public activate endpoint are exactly `uid`, `license_key`, `first_name`, `last_name`, `user_email` — no further iterations expected on this front

---

## [1.1.0] — 2026-05-08

Linux host onboarding parity. Minor version bump because this introduces a new feature (a dedicated Linux bootstrap script + agent endpoint + UI), not just bug fixes.

### Added
- **Linux host onboarding parity with Windows.** New `scripts/linux/Enable-PatchPilotSSH.sh` creates a dedicated `patchpilot` system user (no password, key-only login), authorizes the PatchPilot SSH public key in `~patchpilot/.ssh/authorized_keys`, and writes `/etc/sudoers.d/patchpilot` with `NOPASSWD: SETENV:` entries scoped to the host's package manager (apt/dnf/yum/zypper/pacman) plus `/sbin/reboot` and `/sbin/shutdown` — no `ALL=(ALL) NOPASSWD: ALL` shape, no SSH-as-root requirement. Distro family is detected from `/etc/os-release` (`ID` + `ID_LIKE`); Debian/Ubuntu, RHEL family (RHEL/CentOS/Fedora/Rocky/Alma/OracleLinux), SUSE/openSUSE, and Arch are supported. Mirrors the existing macOS/Windows scripts (idempotent, validates the sudoers fragment with `visudo -cf` before installing, restores SELinux contexts on the `.ssh` directory)
- **`/api/settings/linux-agent` public endpoint** serves a curl-pipe-able bootstrap that downloads the script with the operator's default SSH public key already injected. Mirrors the `/macos-agent` and `/windows-agent` endpoints. Operators run `curl -fsSL <url>/api/settings/linux-agent | sudo bash` on each Linux host
- **"+ Add Linux Host" button** in Settings → Hosts (alongside the macOS and Windows buttons), opening a modal that displays the curl-pipe command and pre-fills SSH user `patchpilot` / port `22` for the new host. The empty-state CTA in the Hosts tab gets the same button. The macOS path remains unchanged (operator's own user is the right shape there because Apple ID / mas tie patching to the logged-in account); only the Linux path gets the dedicated service-account treatment

### Notes
- Existing Linux hosts onboarded as `root` keep working; the script does not touch their root authorized_keys. Migration is an in-PatchPilot edit (change `ssh_user` on the host record to `patchpilot` after running the script and confirming connectivity)
- Database column defaults, Pydantic model defaults, and the `DEFAULT_SSH_USER` env-var fallback still default to `root` for first-time setup. Operators can flip `default_ssh_user` in Settings → General if they want every newly-added host to default to `patchpilot`

---

## [1.0.4] — 2026-05-08

### Fixed
- **Freemius activation no longer fails with `last_name is a required parameter.`** v1.0.3 added `first_name` to the activate.json payload but only sent `last_name` and `email` when the activating PatchPilot admin had them populated. Freemius cascade-validates all three when the license_key isn't pre-bound to a customer (i.e. dashboard-created test licenses) and rejects on the first missing field, so v1.0.3 cleared the `first_name` rejection and immediately tripped on `last_name`. The provider now always sends `first_name`, `last_name`, and `email` with sentinels (`"PatchPilot"`, `"User"`, `"patchpilot@localhost"`) when the admin's record doesn't supply them. Same change applied to `validate()`, which re-POSTs `activate.json` for idempotent state checks. For checkout-purchased licenses the customer is already bound at purchase, so the sent values land on the install record, not the customer record

---

## [1.0.3] — 2026-05-08

License activation hardening — two related fixes after v1.0.1 didn't fully clear the activation path on a fresh k3s install.

### Fixed
- **Freemius activation no longer fails with `first_name is a required parameter`.** Freemius's `POST /v1/products/{product_id}/licenses/activate.json` requires a `first_name` field on every call (it's used to materialize the customer record on activation when the license isn't pre-bound to a user, e.g. licenses created manually in the Freemius dashboard for testing). The provider was POSTing only `{uid, license_key}`. `backend/license_providers/freemius.py` now includes `first_name` (and optional `last_name` / `email`) in both `activate` and `validate` calls. Values are sourced from the activating PatchPilot admin user (`username` → `first_name`, `email` → `email`); a `"PatchPilot"` sentinel is used if the admin record has no username. For real-customer-purchased licenses the customer is already bound at checkout, so the sent `first_name` satisfies API validation without affecting the customer record
- **Pre-v1.0.1 deployments self-heal on update.** `_product_id()` in the Freemius provider now sanity-checks `PATCHPILOT_FREEMIUS_PRODUCT_ID` and falls back to the project default `28811` if the value is empty or non-numeric. The pre-v1.0.1 `install-k3s.sh` rendered `04-backend.yaml` with the literal string `${PP_FREEMIUS_PRODUCT_ID:-28811}` as the env value (because the variable wasn't in the envsubst allowlist); since PatchPilot's in-app self-update only bumps the image tag and never re-renders the manifest, that broken env value would persist forever without operator intervention. The defensive fallback closes the loop — affected deployments now activate successfully on first try after self-updating to v1.0.3, and the operator gets a log line with the exact `kubectl set env` command to repair the manifest at their leisure

### Changed
- **`LicenseProvider.activate` Protocol gained three optional kwargs** (`email`, `first_name`, `last_name`). The LemonSqueezy provider accepts and discards them — LS keys customer info off the license itself. Freemius uses them for the API call described above

---

## [1.0.2] — 2026-05-08

### Security
- **Bumped `python-multipart` 0.0.26 → 0.0.27** ([GHSA-59g5-xgcq-4qw3](https://github.com/linit01/patchpilot/security/dependabot/5), severity: high). The vulnerable version's multipart parser reads a part's headers section without bounding the byte count, so a slow-drip request with no terminating CRLF can pin a worker on CPU/memory until the connection drops — a classic DoS. PatchPilot's `multipart/form-data` surface (SSH key upload and backup-restore archive upload) is auth-gated, so the unauthenticated blast radius was small, but bumping the dep closes the auth'd-low-priv-user vector flagged by GHSA

---

## [1.0.1] — 2026-05-08

Fresh-install bug-fix release. Three issues found while bringing up PatchPilot on a new k3s server.

### Fixed
- **License activation no longer fails with `Invalid request path.`** `k8s/install-k3s.sh` was rendering `templates/04-backend.yaml` via `envsubst` with an explicit variable allowlist that omitted `PP_LICENSE_PROVIDER` and `PP_FREEMIUS_PRODUCT_ID`. The placeholders `${PP_LICENSE_PROVIDER:-freemius}` / `${PP_FREEMIUS_PRODUCT_ID:-28811}` were therefore copied **literally** into the rendered manifest, so the deployed pod's env var contained the literal string `${PP_FREEMIUS_PRODUCT_ID:-28811}` and the Freemius client POSTed to `/v1/products/${PP_FREEMIUS_PRODUCT_ID:-28811}/licenses/activate.json` — which Freemius rejects with `not_implemented: Invalid request path.` Both variables are now exported and added to the envsubst allowlist, with `:=freemius` / `:=28811` defaults applied if the install script is invoked without them set
- **Setup wizard's License step no longer 401s with `Authentication required`.** Commit 1c0090c (the v1.0.0 hardening pass) added `Depends(require_full_admin)` to `/api/license/activate`, but `/api/setup/complete` only created the admin user — it did not establish a session — so the wizard's step 7 fetch had no `patchpilot_session` cookie. `setup_api.py` now creates a session row and sets the session cookie immediately after the trial is started, mirroring the legacy `/auth/setup` endpoint. The user is auto-logged-in for the License step (and lands on the dashboard already authenticated)
- **Webinstall wizard's Storage step no longer suggests a fictional StorageClass.** The PostgreSQL StorageClass input was hardcoded to `local-data`, which doesn't exist on a stock k3s install (only `local-path` does). The input is now a placeholder, and `loadStorageClasses()` pre-fills it from the cluster's actual detected StorageClasses on entry to page 4 — preferring a name that suggests Retain (`local-data`, `*-retain`) when one exists, otherwise the first detected class. The Pydantic default in `webinstall/server.py` was also flipped from `"local-data"` to `""` for consistency

---

## [1.0.0] — 2026-04-30

**General availability.** PatchPilot exits beta with a small but pointed pre-GA hardening pass.

### Security
- **License management endpoints now require `full_admin` auth.** Previously `/api/license/activate`, `/deactivate`, and `/validate` were unauthenticated, meaning any LAN visitor reaching the backend could deactivate the active license (freeing the activation slot and downgrading the install to trial) or hammer activate with arbitrary keys. All three mutating endpoints now use `Depends(require_full_admin)`. `/api/license/status` remains public — the dashboard's trial banner reads it pre-login by design
- **Session cookies carry the `Secure` flag on HTTPS deployments.** `auth.py` adds a `_cookie_secure()` helper that infers from `APP_BASE_URL` (`https://` → True) and honors an explicit `COOKIE_SECURE=true|false` override. The default LAN-HTTP deployment is unchanged; HTTPS reverse-proxy deployments automatically get Secure cookies without any operator action

### Fixed
- **Fresh k3s installs no longer carry stale playbooks across upgrades.** The `seed-ansible` initContainer in `k8s/templates/04-backend.yaml` was using `cp -rn` (no-clobber); since v0.17.6-beta the rendered `k8s/deployment.yaml` had the `cp -rf` fix but the template — which `install-k3s.sh` re-renders at install time via envsubst — never received it. The template now matches the rendered file
- **Docker installs now generate a strong PostgreSQL password automatically.** `install.sh` previously only replaced the Fernet key placeholder, leaving `POSTGRES_PASSWORD=CHANGE_ME_STRONG_PASSWORD` as the literal password unless the user manually edited `.env`. The install script now generates a 24-byte URL-safe random password alongside the Fernet key

### Changed
- **`docker-compose.yml` requires `POSTGRES_PASSWORD` to be set explicitly.** The `${POSTGRES_PASSWORD:-patchpilot}` weak fallback is replaced with `${POSTGRES_PASSWORD:?...}` so a missing or empty value causes Compose to fail fast with a clear error instead of silently using a known default
- **Cleaned up dead code in `/api/auth/setup`.** The setup endpoint previously contained a check referencing a hardcoded bcrypt hash for an `admin/admin` default user that hasn't been seeded by any migration in the current codebase. Replaced with a simple `SELECT COUNT(*) FROM users` gate

### Documentation
- README and PROJECT_SUMMARY version + status flipped to v1.0.0 / GA. CHANGELOG now leads with this entry

---

## [0.19.0-beta] — 2026-04-30

### Changed
- **Default license provider switched from LemonSqueezy to Freemius**: the three runtime defaults (`backend/license_providers/__init__.py`, `docker-compose.yml`, `k8s/templates/04-backend.yaml`) now resolve `PATCHPILOT_LICENSE_PROVIDER` to `freemius` instead of `lemonsqueezy` when the env var is unset. PatchPilot's official Freemius product ID (28811) is also baked in as the default for `PATCHPILOT_FREEMIUS_PRODUCT_ID`. Operators who want to opt back to LemonSqueezy can set `PATCHPILOT_LICENSE_PROVIDER=lemonsqueezy` in `.env` (docker compose) or via the `PP_LICENSE_PROVIDER` install-time variable (k8s). The LemonSqueezy provider module remains in the repo and is fully functional — only the default has changed
- **Rendered `k8s/deployment.yaml` includes the license env vars**: previously these only existed in `k8s/templates/04-backend.yaml`, which meant a `kubectl apply` against the rendered file (e.g. for new installs that bypass the install script) silently fell back to the code-level default. The rendered file now ships with both `PATCHPILOT_LICENSE_PROVIDER=freemius` and `PATCHPILOT_FREEMIUS_PRODUCT_ID=28811` baked in
- **`.env.example` comment updated** to reflect the new default and document the opt-back-to-LS env var

### Notes
- **No customer migration required** — there were no LemonSqueezy customers in production; LS was used in sandbox only during the licensing infrastructure shakeout. The original v0.18.0-beta CHANGELOG entry mentioned "migrate existing active LS customers individually" as the cutover plan; that section did not apply because no such customers existed
- **Buy page** — `getpatchpilot.app/buy` now Cloudflare-redirects to the Freemius hosted checkout (`https://checkout.freemius.com/app/28811/plan/47418/`). The marketing site at `getpatchpilot.app` has a "Buy a License" CTA in the hero pointing at the same URL
- **LS sandbox archival** — the LemonSqueezy sandbox products will be deactivated on the LS side as a separate operational step

---

## [0.18.2-beta] — 2026-04-30

### Fixed
- **Validation failures now stick to the DB**: when the license server returns an authoritative reject (4xx with an explicit error like "license_key not found" or "quota reached"), `license.py` now writes `license_status='expired'` to the settings table so the UI's status badge and subsequent `/api/license/status` calls reflect reality. Previously, a failed `/api/license/validate` returned the rejection in the HTTP response body but didn't update the cached state, leaving the UI showing "Licensed" for an install that the server had revoked. Same fix applied in the periodic background check
- **Transient vs authoritative split in the Freemius provider**: `freemius.py` now treats 5xx responses as transient by raising (so `license.py`'s exception path triggers and the 30-day grace period applies), while 4xx responses still return `ok=False` with the parsed error (authoritative — propagates to the DB per the fix above). Without this split, a brief Freemius outage would have flipped every active license to `expired` because all non-2xx responses were being mapped the same way

---

## [0.18.1-beta] — 2026-04-30

### Fixed
- **Freemius activation failed with `The uid string is limited to 32 characters`**: PatchPilot's `install_uuid` is generated by Python's `uuid.uuid4()` which produces a 36-character string with hyphens (`550e8400-e29b-41d4-a716-446655440000`). Freemius caps the `uid` field at 32 characters, expecting the hyphen-stripped hex form. `freemius.py` now normalizes the uid in `activate`/`validate`/`deactivate` via a `_normalize_uid()` helper that strips hyphens, and the activate path returns the normalized form as `instance_id` so subsequent calls pass through unchanged. The stripping is idempotent so calling validate/deactivate against an already-normalized stored value is safe. LemonSqueezy provider is unaffected (LS has no length limit on `instance_name`)

---

## [0.18.0-beta] — 2026-04-30

### Changed
- **License system extracted behind a provider abstraction**: `backend/license.py` no longer talks to a specific vendor's REST API. A new `backend/license_providers/` package defines a thin `LicenseProvider` protocol with normalized `ActivateResult` / `ValidateResult` / `DeactivateResult` dataclasses; vendor-specific code lives in per-provider modules behind that interface. The active provider is picked at startup via the new `PATCHPILOT_LICENSE_PROVIDER` env var (default `lemonsqueezy` — existing installs see no behavior change unless the env var is flipped). Settings keys (`license_key`, `license_instance_id`, etc.) are unchanged so no DB migration is required
- **LemonSqueezy provider** (`backend/license_providers/lemonsqueezy.py`) — existing LS REST integration moved out of `license.py` verbatim, no behavior change

### Added
- **Freemius provider stub** (`backend/license_providers/freemius.py`) — first-cut implementation of activate/validate/deactivate against `api.freemius.com/v1/products/{pid}/licenses/...`. Uses the no-auth `activate.json` endpoint (sandbox vs production is determined by which key the license was issued under at checkout, not by anything the backend sends). Validation re-issues `activate.json` against the same `(uid, license_key)` pair, relying on Freemius's documented idempotency. Status mapping: `is_block_features=true` → `disabled`, past `expiration` → `expired`, else `active`
- **Freemius env vars** plumbed through `.env.example`, `docker-compose.yml`, and `k8s/templates/04-backend.yaml`: `PATCHPILOT_LICENSE_PROVIDER` and `PATCHPILOT_FREEMIUS_PRODUCT_ID` (default empty; set to `28811` when ready to switch)

### Notes
- **Cutover plan**: ship this build with default-LemonSqueezy behavior so the existing PP install base is unaffected, then test Freemius end-to-end on a non-production install by setting `PATCHPILOT_LICENSE_PROVIDER=freemius` and `PATCHPILOT_FREEMIUS_PRODUCT_ID=28811` in that install's `.env`, walking through activate/validate/deactivate against a sandbox license key. Once verified, the defaults flip in a follow-up release (which became v0.19.0-beta). Trial logic is provider-agnostic so anyone mid-trial when the defaults flip is unaffected. (Note: LS was sandbox-only and had no production customers at the time of this writing — see v0.19.0-beta notes.)
- **Sandbox assumptions to verify**: (1) `activate.json` idempotency — re-calling with the same `(uid, license_key)` should not consume an extra activation slot or fail; if it does, validation switches to the bearer-auth `GET /licenses/{license_id}.json` path; (2) Freemius response field names (`user_first_name` / `user_last_name` / `user_email` / `is_block_features`) — came from secondary docs since the Freemius apiary spec returned an empty fetch, first sandbox call will confirm

---

## [0.16.13-beta] — 2026-04-26

### Fixed
- **macOS patches no longer record empty package lists**: `Apply Homebrew updates` and `Apply macOS system updates` tasks now use `changed_when` so Ansible only flags the host as `changed:` when an actual upgrade happened. Previously, every shell run reported `changed:` (Ansible's default for the `shell` module), which made `_detect_hosts_actually_patched` falsely mark the host as patched and stamp `patch_history` with `pkgs=0` even when nothing was installed
- **softwareupdate labels now appear in patch history**: new Strategy 5 in `_extract_packages_updated` parses `Installing: <label>` lines from the macOS system updates task, so installed labels (e.g. `Command Line Tools for Xcode-15.3`) are stored in `patch_history.packages_updated`
- **UI now refreshes after every check**: `run_ansible_check_task` broadcasts a quiet `hosts_refreshed` WebSocket event when it completes; frontend handler re-pulls the host list without showing a toast/modal. Previously, periodic and manual checks updated the DB but never notified connected UIs, so the dashboard kept showing stale `updates-available` badges until the next 2-minute auto-refresh tick

---

## [0.16.8-beta] — 2026-04-17

### Added
- **macOS system update per-label exclusions**: new `macos_system_excluded_labels` setting (Settings → macOS / App Store) accepts comma-separated `softwareupdate` label prefixes to skip during patching — e.g. `Command Line Tools for Xcode` excludes any version via prefix match
- **Exclusion ID shown for all package types**: `macos-system` packages now show their full `softwareupdate` label (e.g. `Command Line Tools for Xcode-26.4`) as the **Exclusion ID** in the Pending Packages panel and global packages modal, with a copy button — paste into the exclusion field, trim the trailing `-version` suffix to match future versions
- **Filtered per-label patching**: `ansible/check-os-updates.yml` replaces the blunt `softwareupdate -iaR --agree-to-license` with a shell loop that installs each available label individually, skipping any that match an excluded prefix; output reports installed/skipped counts

### Changed
- **Release channel: alpha → beta** — version suffix changes from `-alpha` to `-beta`; sidebar version badge now shows **BETA** instead of ALPHA
- **`macos_system_excluded_labels` playbook var** added to `check-os-updates.yml` vars section, sourced from `MACOS_SYSTEM_EXCLUDED_LABELS` env var (default empty = no exclusions)

### Fixed
- `package_id` was not being passed through from `ansible_runner.py` parse results to `db.upsert_package()` — wired the `package_id` field in the `app.py` upsert call so MAS/winget/macOS-system IDs are actually persisted

---

## [0.16.7-alpha] — 2026-04-17

### Added
- **Package exclusion IDs visible in Pending Packages**: MAS numeric App Store IDs and winget `Package.Id` values are now stored in the `packages` table (`package_id` column, auto-migrated on startup) and displayed in:
  - **Web UI** host detail panel — `ID: <value>` row with a **Copy** button for each `mas`/`winget` package that has an ID
  - **Web UI** global Pending Packages modal — new **Exclusion ID** column (clickable to copy, flashes green)
  - **iOS** host detail packages list — tappable ID row with copy-to-clipboard; icon differs by type (bag for MAS, box for winget)
- **`packages.package_id` DB column**: `ALTER TABLE packages ADD COLUMN IF NOT EXISTS package_id VARCHAR(255)` migration runs at backend startup (step 10)

### Changed
- `backend/database.py` `upsert_package()` accepts and stores `package_id` as 6th parameter
- `backend/ansible_runner.py` MAS parser captures numeric App Store ID from `1234567890 AppName (ver -> ver)` format as `package_id`; winget parser captures dotted `Package.Id` as `package_id`
- `ios/PatchPilot/Models/Host.swift` `Package` struct gains `packageId: String?` field (decoded from `package_id`)

---

## [0.16.0-alpha] – [0.16.6-alpha] — 2026-04-07 – 2026-04-16

### Added — Native iOS App (SwiftUI)
- **iOS app at `patchpilot/ios/`** — native SwiftUI app within the existing monorepo; connects to the existing FastAPI backend over HTTP/HTTPS
- **Backend: Bearer token auth** — `backend/auth.py` `get_current_user()` now checks `Authorization: Bearer <token>` header before falling back to cookie; login response returns `token` in JSON body for Keychain storage
- **`APIClient.swift`** — `URLSession` wrapper with automatic `Authorization: Bearer` header injection; clears token on 401
- **`KeychainHelper.swift`** — secure Keychain storage for `session_token` and `server_url`
- **`AuthService.swift`** — login/logout, session validation via `/api/auth/me` (`MeResponse` envelope)
- **`WebSocketService.swift`** — `URLSessionWebSocketTask` for real-time Ansible output at `/ws/patch-progress?token=<token>`; detects `{"type":"complete"}` JSON completion signal
- **`HostService.swift` / `PatchService.swift`** — host CRUD, check, patch (multi-host `PatchResponse` struct)
- **Dashboard** — stats cards, Swift Charts stacked bar for patch activity with wrapping `FlowLegend` component and per-OS color coding
- **Host List** — searchable/filterable list with status badges; "Patch All" opens 3-step sheet (select → confirm → live progress); refreshes on app foreground via `UIApplication.didBecomeActiveNotification`
- **Host Detail** — independent async loading for packages and history; `package_id` copy button for exclusion IDs; shows `packageError` inline
- **Patch Confirm Sheet** — 3-step (host select with checkboxes → sudo password → WebSocket live terminal); always dismissible; "Safe to close" note during patching
- **Settings** — server URL config, user profile, logout
- **`XcodeGen` project.yml** — generates `PatchPilot.xcodeproj`; custom `Info.plist` with `NSAllowsArbitraryLoads: true` for HTTP dev access
- **App icon** — 1024×1024 center-cropped from `frontend/patchpilot-icon.jpeg`
- **TestFlight Internal** — distributed via Xcode Cloud; Internal Only (no App Store review required)

### Fixed (iOS)
- Login "data couldn't be read" — `/api/auth/me` envelope (`{authenticated, user}`) decoded via `MeResponse` wrapper; `token` made optional in `LoginResponse`
- Packages spinning forever — `Package.CodingKeys` fixed (`packageName = "package_name"`); independent `async let` loading so history failure doesn't block packages
- Back button broken — `WebSocketService.handleMessage()` now parses JSON `{"type":"complete"}` instead of scanning plain text; `PatchConfirmSheet` `interactiveDismissDisabled` removed
- Multi-host patch decode error — `HostService.patchHosts()` uses `PatchResponse` struct (not `[String:String]`)
- Package count stale — added `onReceive(UIApplication.didBecomeActiveNotification)` to refresh on foreground

---

## [0.14.21-alpha] — 2026-04-05

### Changed
- **`install.sh --docker` (Docker Compose path)**: default install now runs `docker compose pull` then `up -d` so normal installs use published images from Docker Hub instead of `compose build`
- **`./install.sh --docker --developer`**: builds from local source using `docker-compose.developer.yml` (then `up -d`) for contributors who need image builds
- **`install_docker`**: changes to the repo root (`SCRIPT_DIR`) before invoking Compose so `docker-compose.yml` resolves when the script is run from another working directory

### Documentation
- **README.md** / **QUICKSTART.md**: describe the getpatchpilot.app one-liner as bootstrap → Docker Compose → image pull → dashboard, with first-run configuration in **`setup.html`**; optional pre-deploy **`./install.sh --web`** / **webinstall/** called out separately
- **README.md** / **QUICKSTART.md**: Linux Docker access (e.g. `docker` group, non-root installer); manual upgrades document `docker compose pull && docker compose up -d` plus developer/local build commands

---

## [0.13.14-alpha] — 2026-03-25

### Added
- **OS icons in Dashboard and Settings**: small color SVG icons (Apple grey, Windows blue, Tux yellow/black) appear next to the OS family in the Dashboard hosts table, host detail panel, and Settings hosts list; unknown OS types show a generic server icon

### Fixed
- **Homebrew packages no longer show UNKNOWN badge**: `brew outdated` now runs with `--verbose` flag to emit version info (`pkg (ver) < ver`) that the parser can match; added bare package name fallback for Darwin hosts as a safety net

---

## [0.13.13-alpha] — 2026-03-24

### Fixed
- **Windows Update (PSWindowsUpdate) packages no longer show UNKNOWN badge**: added `winupdate` parser in `ansible_runner.py` that detects `KB#` in PACKAGE lines and extracts a clean title; PSWindowsUpdate check in `check-os-updates.yml` now emits structured `Title (KB#) installed -> available` format
- **macOS system update duplicates eliminated**: `softwareupdate -l` Title lines (tab-prefixed duplicates of `* Label:` lines) are now detected and skipped — handles both real tab characters and Ansible's literal `\t` escaping
- **Show update status combines Windows sources**: the Jinja2 `elif` chain that hid winupdate counts when winget packages existed is replaced with a combined block that sums both sources into one total
- **Ghost host bug**: deleted hosts no longer reappear after the next periodic check — `app.py` now snapshots current DB hostnames before the upsert loop and skips any hostname that was removed while Ansible was in-flight

---

## [0.13.12-alpha] — 2026-03-24

### Fixed
- **Windows Update packages parsed as `winupdate` type**: first pass at KB-based parser for PSWindowsUpdate PACKAGE lines (refined in 0.13.13)
- **macOS `Title:` line noise filter**: initial skip for `softwareupdate -l` duplicate Title lines (tab escaping fix in 0.13.13)

---

## [0.13.11-alpha] — 2026-03-24

### Added
- **Windows Update support via PSWindowsUpdate**: new scheduled task `PP-WinUpdate` for checking and applying OS-level Windows Updates alongside winget app updates; `winupdate_enabled` setting (default: false) gates the feature; `Enable-PatchPilotSSH.ps1` bootstraps the PSWindowsUpdate module and creates the scheduled task
- **Separate winget and winupdate patching tasks**: `check-os-updates.yml` now has distinct check/apply paths for winget (app-level) and Windows Update (OS-level), each with their own output files and scheduled tasks

---

## [0.13.10-alpha] — 2026-03-23

### Fixed
- **Dashboard donut chart colors**: update type chart now uses a stable color palette instead of random assignment; `unknown` gets a distinct grey
- **Homebrew patch activity tracking**: `_extract_patched_packages()` Strategy 4 now parses brew upgrade output (`==> Upgrading pkg` + version lines) so Homebrew patches appear in patch history with correct counts
- **Copy button reliability**: clipboard copy for SSH keys and setup commands no longer fails silently on non-HTTPS contexts

---

## [0.13.9-alpha] — 2026-03-23

### Added
- **Windows agent setup endpoint**: `/api/setup/windows-agent` serves the `Enable-PatchPilotSSH.ps1` script with the default SSH public key pre-embedded — users download one script and run it, no manual key copy needed
- **"Add Windows Host" button**: Hosts page now shows a dedicated button that opens a modal with the PowerShell setup command and copy button

### Fixed
- **Connection test OS auto-detect**: `os_family` from the SSH connection test is now correctly passed through both the create and edit host flows

---

## [0.13.8-alpha] — 2026-03-23

### Added
- **Windows agent setup endpoint and Add Windows Host button**: initial implementation (refined in 0.13.9)
- **`Enable-PatchPilotSSH.ps1` improvements**: winget source agreement acceptance during setup, network profile auto-fix for Public → Private, PSWindowsUpdate pre-install step

---

## [0.13.7-alpha] — 2026-03-23

### Fixed
- **`os_family` auto-detect now works on both create and edit**: previously `os_family` from the connection test was only passed during host creation; if a host was re-added (edit path), it was silently dropped, causing the first host check to fail with `unreachable` because Ansible didn't know to use PowerShell
- **`backend/settings_api.py`**: `HostUpdate` model now accepts `os_family`; the dynamic UPDATE query includes `os_family` when provided
- **`frontend/settings.html`**: `os_family` from the connection test is now included in both create and edit save requests

---

## [0.13.6-alpha] — 2026-03-22

### Added
- **Live winget package streaming in patch logs**: patch output now shows per-package status during Windows patching — `📦 [host] [1/4] PackageId (ver)`, `✅ installed`, `❌ failed (exit code)`, `⚠️ skipped (different install technology)`
- **Windows reboot handling**: after winget patching, checks registry keys and winget output for reboot indicators; reboots the host if `Allow Auto-Reboot` is enabled, matching Linux behavior
- **`allow_auto_reboot` respected on both Linux and Windows**: reboot tasks now check the per-host setting; if disabled, host shows `Reboot Required: Yes` without rebooting

### Changed
- **SSH connection timeout reduced to 10 seconds** for both check and patch runs — improves scan time when offline hosts are in the inventory
- **Async progress messages** now use generic "Package updates in progress" instead of hardcoded "App Store downloads"

### Fixed
- **Winget patch log package count**: `_extract_packages_updated()` now parses `stdout_lines` from the Ansible JSON blob (Strategy 3) — previously the single-line JSON format caused the sequential `Found`/`Successfully installed` tracker to fail, resulting in 0 packages recorded

---

## [0.13.3-alpha] — 2026-03-22

### Added — Windows Phase 2: Exclusions & Auto-Detect
- **Windows/Winget exclusion settings**: new Settings > General > Windows/Winget section with pill-based UI for managing excluded winget package IDs, mirroring the existing macOS/App Store exclusion pattern; `Microsoft.Edge` is pre-filled as the default exclusion because Edge uses a different install technology and cannot be upgraded via winget
- **Auto-detect Windows on host creation**: the connection test stores `detected_os` in the frontend; when saving a new host, `os_family` is included in the create request so the first host check works immediately without manual SQL bootstrapping
- **Network profile auto-fix in PS setup script**: `Enable-PatchPilotSSH.ps1` now detects Public network profiles and switches them to Private automatically, preventing the SSH connectivity issue that blocked connections on fresh Windows installs

### Changed
- **`backend/app.py`**: seeds `winget_excluded_ids` setting with `Microsoft.Edge` default on startup
- **`backend/settings_api.py`**: `HostCreate` model accepts optional `os_family`; INSERT includes `os_family` from connection test auto-detection
- **`backend/ansible_runner.py`**: passes `WINGET_EXCLUDED_IDS` env var to both check and patch playbook runs from DB settings
- **`ansible/check-os-updates.yml`**: winget check task filters excluded package IDs before emitting PACKAGE lines; added `winget_excluded_ids` playbook var from env; apply task uses `--force` flag
- **`frontend/settings.html`**: Windows/Winget exclusion pill UI with add/remove/save; connection test captures `detected_os` and passes it to host creation; `loadGeneralSettings` loads `winget_excluded_ids` on page init
- **`scripts/windows/Enable-PatchPilotSSH.ps1`**: auto-detects and fixes Public network profiles to Private before firewall configuration

---

## [0.13.1-alpha] — 2026-03-21

### Added — Windows Host Support (Phase 1)
- **Windows client management via SSH**: PatchPilot can now manage Windows 10/11 hosts over OpenSSH with PowerShell as the remote shell
- **`Enable-PatchPilotSSH.ps1` setup script**: creates a dedicated `patchpilot` local admin service account (hidden from login screen, random password, key-only auth), installs/configures OpenSSH Server, sets firewall rules (all profiles), configures `sshd_config` for public key auth, sets PowerShell as default SSH shell, installs the SSH public key in both user and `administrators_authorized_keys`, optionally installs PSWindowsUpdate module, creates `PP-WingetCheck` scheduled task for winget update detection, and initializes winget source agreements — all in a single 10-step automated script
- **Winget app update detection**: Ansible playbook checks for available winget updates on Windows hosts via a scheduled task mechanism (required because winget's MSIX sandbox does not work in non-interactive SSH sessions); detected updates are displayed in the dashboard with `WINGET` type badges, package IDs, and version numbers
- **Winget app patching**: `PATCH THIS HOST` applies all available winget updates via `winget upgrade --all` using the scheduled task approach; temporarily swaps the `PP-WingetCheck` task action to an apply command, waits up to 30 minutes for completion with Ansible async/poll heartbeats, captures full output, then restores the original check action
- **`ansible.windows` collection**: added to Dockerfile so Windows fact gathering and `win_shell` module work out of the box
- **Auto-detect Windows OS on connection test**: the SSH connection test runs `echo $env:OS` to detect Windows hosts and automatically sets `os_family=Windows` in the database, eliminating manual bootstrapping
- **IP address fallback**: when `ansible_default_ipv4` is unavailable (common on Windows), the parser uses the hostname as the IP address if it's already an IPv4 address

### Changed
- **`backend/ansible_runner.py`**: Windows hosts receive `ansible_shell_type=powershell`, `ansible_connection=ssh`, and `ansible_become_method=runas` in the dynamic inventory; HOSTINFO regex updated to capture multi-word OS names (e.g., "Microsoft Windows 11 Home"); winget package parser added with permissive regex that handles winget's Unicode-truncated names; PACKAGE line parser now strips trailing JSON quotes
- **`backend/settings_api.py`**: connection test command changed from `uname -a` (Linux-only) to `hostname` (cross-platform); OS detection via `echo $env:OS` with auto-write to database
- **`backend/database.py`**: `upsert_host` uses `CASE WHEN` to preserve existing `os_family`, `os_type`, and `ip_address` when new values are empty — prevents failed checks from blanking known OS info
- **`ansible/check-os-updates.yml`**: added Windows winget check tasks (via scheduled task trigger, output file parsing), winget package emit, winget status reporting, and winget apply-updates tasks
- **`Dockerfile`**: added `RUN ansible-galaxy collection install ansible.windows`

### Fixed
- **`backend/update_checker.py`**: `_read_version()` now matches `app.py` priority order (VERSION file first, `APP_VERSION` env fallback) — previously the reversed order caused the update checker to report stale versions after in-app upgrades
- **`backend/update_checker.py`**: k8s `_apply_update_k8s()` now patches the `APP_VERSION` environment variable on the backend deployment via `kubectl patch` with strategic merge — previously only the image tag was updated, leaving the env var stale

---

## [0.12.0-alpha] — 2026-03-17

### Added — LemonSqueezy License Validation
- **License activation via LemonSqueezy**: `POST /api/license/activate` calls LemonSqueezy's License API to activate the key with a unique install UUID, binding the key to one installation
- **Machine binding**: install UUID generated on first setup, persisted in database; LemonSqueezy enforces `activation_limit: 1` — key sharing across machines is blocked
- **License validation**: `POST /api/license/validate` endpoint for manual re-validation; confirms key status (active, expired, disabled) with LemonSqueezy
- **License deactivation**: `POST /api/license/deactivate` calls LemonSqueezy to free the activation slot, allowing the key to be used on a different machine
- **Periodic background validation**: every 7 days, the backend validates the license with LemonSqueezy to detect subscription expiry or admin revocation
- **30-day grace period**: if LemonSqueezy API is unreachable, the cached validation allows continued use for up to 30 days before blocking
- **Customer info display**: customer name and email from LemonSqueezy stored and shown in the License settings tab
- **Subscription management**: subscription expiry, cancellation, and admin-disabled states detected via validation and reflected in the app status

### Changed
- **`backend/license.py`** rewritten: replaced placeholder "any key works" logic with full LemonSqueezy License API integration using `httpx`
- **`backend/app.py`**: added `periodic_license_check()` background task launched at startup

---

## [0.11.1-alpha] — 2026-03-17

### Added — License & Trial System
- **14-day trial**: starts automatically when first-run setup completes; stored in settings table
- **Trial banner**: dashboard shows amber "Trial: X days remaining" banner with link to purchase
- **Trial expired overlay**: full-screen blocking overlay when trial ends, with purchase link and license key entry
- **License key activation**: Settings → License tab with status display, key input, activate/deactivate
- **`backend/license.py`** — new module: `start_trial()`, `get_license_status()`, `enforce_license()`, `enforce_trial_active()`
- **API endpoints**: `GET /api/license/status`, `POST /api/license/activate`, `POST /api/license/deactivate`
- **Backup/restore gated**: create, download, upload, restore, and delete backup endpoints return 403 without an active license (trial users see a lock overlay on the Backup & Restore tab)
- **`LICENSE`** file — proprietary software license replacing MIT

### Added — Landing Page & Installer
- **`getpatchpilot.app`** — landing page on Cloudflare Pages with LCARS-themed design, feature cards, deployment paths, and screenshot gallery with click-to-expand lightbox
- **`curl | bash` bootstrap installer** — `curl -fsSL https://getpatchpilot.app/install.sh | bash` downloads PatchPilot via git clone or release tarball, detects piped vs interactive mode, auto-selects download method when non-interactive
- **Web wizard is now the default** install mode (option 1 when running `./install.sh` with no flags)

### Changed
- **License badge**: README badge changed from MIT to Proprietary
- **Install mode order**: `./install.sh` interactive menu now lists Web Wizard first (default), then Docker Compose, then K3s

### Removed
- **Orphan files**: `NOTES`, `install_dependencies.sh`, `install.html.installer`, `push_new_build.sh.old`, `CHANGELOG-v0.9.7a.md`, `k8s/install-k3s.sh.orig`, `k8s/install-k3s.sh.rej`

### Security
- **Repo sanitized**: personal data (emails, IPs, hostnames, paths) scrubbed from all files and git history via `git filter-repo`
- **`.gitignore` hardened**: added entries for `.env`, generated certs, tarballs, and developer-only scripts
- **GitHub security features enabled**: Dependabot alerts, secret protection, push protection

---

## [0.11.0-alpha] — 2026-03-16

### Added — Multi-User Role-Based Access Control (RBAC)
- **Three-tier role model**: `full_admin` (app owner, exactly one), `admin` (manage own resources), `viewer` (read-only)
- **Resource ownership**: `created_by` column added to `hosts`, `saved_ssh_keys`, and `patch_schedules` tables with automatic backfill on upgrade
- **API-level scoping**: all host, SSH key, schedule, stats, charts, alerts, and patch-history endpoints filtered by ownership for `admin` users
- **Write guards**: `viewer` role blocked from all mutating endpoints (create, update, delete, patch, check)
- **Full Admin filter dropdown**: `[All Users ▾]` dropdown on Dashboard for `full_admin` to view resources by owner
- **Owner column**: Dashboard hosts table, Settings → Hosts, SSH Keys, and Schedules all show resource owner (full_admin only)
- **Sidebar scoping**: `admin` sees only Manage Hosts, SSH Keys, Schedules; `viewer` sees no management links or action buttons
- **Settings tab scoping**: `admin` hidden from General, Users, Advanced, Backup, Updates tabs; `viewer` redirected to dashboard
- **Role badges**: User management table shows "Full Admin" / "Admin" / "Viewer" with color-coded badges; delete button hidden for full_admin account
- **`backend/rbac.py`** — new module centralizing ownership helpers (`owner_id`, `verify_host_ownership`, `verify_schedule_ownership`, `verify_ssh_key_ownership`)
- **Startup migration**: `ensure_rbac_columns()` adds `created_by` columns, migrates `admin` → `full_admin` role, backfills existing resources to the app owner

### Added — Debug Logging Toggle
- **Pill switch** in Settings → Advanced to enable/disable verbose debug logging at runtime
- **`GET/PUT /api/debug`** endpoints (full_admin only) to read/toggle debug mode
- **Persisted to DB** via `debug_mode` setting — survives container restarts
- **Runtime effect**: toggles Python log levels on root + third-party loggers (uvicorn, asyncpg, httpx, paramiko) between DEBUG and INFO without restart

### Added — Docker Hub Update Fallback
- **Update checker fallback**: when GitHub Releases API returns 404/403 (private repo, no token), automatically falls back to Docker Hub Tags API
- Queries `hub.docker.com/v2/repositories/linit01/patchpilot/tags` for the latest `backend-*` tag
- Eliminates the need for `GITHUB_TOKEN` on Kubernetes deployments

### Changed
- **Email field made optional**: `users.email` column is now nullable; setup wizard no longer requires email; auto-generates `{username}@patchpilot.local` when not provided; Docker and k3s installers are now consistent
- **Ansible playbook path fields removed** from Docker web installer, k3s web installer, `webinstall/server.py`, `install-k3s.sh`, and config YAML files — playbook is baked into the Docker image and synced at startup
- **Backup retention logic rewritten**:
  - Uninstall backups (`*_uninstall.tgz`) excluded from retention count and never pruned
  - Companion `_ENCRYPTION_KEY.txt` files deleted when their archive is pruned
  - At least one encryption-key-bearing backup preserved (only if no kept backup has the key)
  - Previously, all backups with encryption keys were skipped, causing retention to never clean up
- **Backup upload endpoint** now accepts both `.tar.gz` and `.tgz` files (was `.tar.gz` only)
- **Backup health endpoint** disk size calculation now counts both `.tgz` and `.tar.gz` files
- **`require_admin`** now accepts both `full_admin` and `admin` roles
- **Uninstall, Backup/Restore, Settings, Update endpoints** restricted to `require_full_admin`
- **User management** restricted to `full_admin` only; cannot create another `full_admin` or delete the `full_admin` account

### Fixed
- **Sensitive data in logs**: converted 15+ `print()` statements in `ansible_runner.py` to proper `logger.debug()` calls; **removed SSH private key content** that was being printed to stdout (first 50 chars of decrypted key)
- **Test connection debug prints**: converted all diagnostic `print()` statements in `settings_api.py` to `logger.debug()`, controlled by the debug toggle
- **Encryption test harness**: removed `print(f"Decrypted: {decrypted}")` from `encryption_utils.py` test block
- **Owner column race condition**: Settings page data loads (hosts, SSH keys, system info) moved to after auth check completes, so `_ppUserRole` is set before tables render
- **Sidebar version update badge**: fixed not showing without manual refresh

### Security
- **SSH key content no longer logged**: `ansible_runner.py` line 129 previously printed `Decrypted key for {hostname}: {decrypted_key[:50]}...` to stdout on every Ansible check — removed
- **All debug output now gated**: sensitive diagnostic prints converted to `logger.debug()` and controlled by the debug toggle (off by default)
- **Viewer role enforced at API level**: all write endpoints return 403 for viewer role, not just hidden in UI

---


## [0.10.0-alpha] — 2026-03-12

### Added
- **In-app update checker and upgrade system** — PatchPilot can now detect new releases
  via the GitHub Releases API and apply updates directly from the Settings → Updates tab.
  - **Sidebar badge** — a pulsing cyan "Update available" indicator appears beneath the
    version tag when a newer release is found. Re-checks on every dashboard refresh cycle.
  - **Settings → Updates tab** — shows current vs latest version, release notes, channel
    (pinned or latest), install mode (Kubernetes or Docker Compose), and an "Update Now" button.
  - **Configurable check interval** — enable/disable automatic checks; interval options from
    1 hour to 1 week. Stored in the `settings` table.
  - **Kubernetes update path** — uses `kubectl set image` on both backend and frontend
    deployments, then `kubectl rollout restart` to pick up new images.
  - **Docker Compose update path** — rewrites image tags in `docker-compose.yml`, pulls new
    images with `docker pull`, then spawns a `docker:cli` helper container (same pattern as
    uninstall) that stops the old containers and runs `docker compose up -d` to bring up new
    ones. Avoids the "container can't restart itself" problem.
  - **Frontend progress UI** — progress bar with reconnect handling; polls the backend after
    restart to detect the version change and auto-reloads the page.
  - **Private repo support** — reads `GITHUB_TOKEN` from environment (env-only, never exposed
    in UI or docs) for authenticated GitHub API access.
- **CI/CD: automatic GitHub Release creation** — `softprops/action-gh-release@v2` with
  `generate_release_notes: true` added to the Docker build-push workflow. Releases are now
  created automatically when a `v*` tag is pushed. Workflow permissions upgraded from
  `contents: read` to `contents: write`.
- **Backup: standalone encryption key file** — when "Include encryption key in backup" is
  checked, a `<backup_name>_ENCRYPTION_KEY.txt` file is now written alongside the `.tar.gz`
  in the backup directory. Operators can grab the key without extracting the tarball.
- **Backup: retention protection for key-bearing backups** — `_enforce_retention()` now
  checks `backup_metadata.json` inside each archive before deletion. Backups that include
  the encryption key are never pruned by the retention policy.
- **`docker-compose-plugin`** added to the backend Dockerfile so `docker compose` (v2) works
  inside the container for the update helper.
- **`backend/update_checker.py`** — new module: GitHub API polling, version comparison
  (PEP 440 via `packaging`), update execution for both k8s and Docker, all API endpoints
  (`/api/updates/status`, `/check`, `/apply`, `/progress`).
- **`scripts/push_new_build.sh`** — helper script to automate version bump, tag, and push
  with confirmation prompts and duplicate tag handling.
- **`scripts/claude-context.sh`** — generates a base64-encoded tarball of the codebase for
  Claude AI chat sessions (excludes secrets, venvs, node_modules).

### Fixed
- **Version display on sidebar** — `app.js` now strips `-alpha`/`-beta` suffix before
  displaying in the sidebar version tag (the HTML has a separate badge for the pre-release
  label). Fixed fallback from em-dash to proper `v—` when API is unreachable.
- **Install mode detection** — `PATCHPILOT_INSTALL_MODE=k8s` is now normalized to `k3s`
  throughout the codebase (`update_checker.py`, consistent with `uninstall_api.py`'s
  cascading detection: env var → k3s kubeconfig → service account token → Docker markers).
- **`kubectl set env` pollution** — documented that `kubectl set env` bakes values into the
  deployment spec, overriding image-level `ENV` on future image tag updates. Update code
  avoids this pattern.

### Changed
- **GitHub Actions workflow** (`docker-build-push.yml`) — `permissions.contents` changed
  from `read` to `write`; added `softprops/action-gh-release@v2` step for automatic
  release creation with auto-generated changelogs.

---

## [0.9.7-alpha] — 2026-03-07

### Fixed
- **`setup_api.py`: missing `await` on `get_db_pool()`** — Two call sites in the setup-restore
  flow called `get_db_pool()` synchronously (without `await`), returning the coroutine object
  instead of the actual pool.  This caused `AttributeError` or silent failures when restoring
  from a backup during first-run setup.
- **Ansible parser: dashboard / host-detail mismatch on update counts** — When Ansible returned
  a status message claiming N updates but zero `PACKAGE:` lines were parseable, the parser
  kept the stale `total_updates` from the status message while the packages table had 0 rows.
  The dashboard showed "65 updates" but host details showed nothing.  The parser now resets
  `total_updates` to 0 when no package details are parsed and adjusts `status` accordingly,
  with warnings logged for investigation.
- **Unchecked hosts keep stale status after Ansible check** — If Ansible aborted early or a
  host was unreachable before `ignore_unreachable` could kick in, hosts that were never
  evaluated kept their old status.  `run_ansible_check_task()` now compares the expected host
  set against what Ansible actually returned and marks the gap as `unreachable` with
  `total_updates=0`.
- **`_ansible_check_lock` / `_ansible_patch_running` stuck forever** — A hanging Ansible process
  or unhandled exception could leave these flags locked permanently, blocking all future checks
  and patches until the container restarted.  Both now have monotonic-clock timeouts
  (10 min for check lock, 30 min for patch flag) with auto-clear and warning logs.
- **Periodic check loop dies silently on exception** — An unhandled exception in
  `run_ansible_check_task()` would kill the `periodic_ansible_check` coroutine permanently.
  The loop now wraps each cycle in try/except with error logging.
- **Scheduler fires before initial host check completes** — On startup (or after restore +
  restart), the scheduler could evaluate schedules before the first Ansible check populated
  host status and `total_updates`.  With stale or zero data it would either skip hosts that
  need patching or patch hosts that are already current.  The scheduler now waits on an
  `_initial_check_done` asyncio Event (120s ceiling) before its first evaluation.
- **Scheduled patches not recorded in `patch_history`** — Manual patches wrote history but
  scheduled patches did not.  `run_scheduled_patch()` now records `patch_history` rows for
  each host (success/fail, packages updated, duration, error message, raw output).
- **Scheduler re-patches already-current hosts on every tick** — The `already_ran_today` gate
  was binary: either all hosts or just the retry list.  If a schedule window was still open
  and no new updates appeared, every host got re-patched every 60 seconds.  The scheduler now
  queries each host's current `status` and `total_updates` and only targets hosts that
  actually need patching (updates > 0, not offline/unreachable) plus any explicit retry hosts.
- **Restore leaves dead connection pools** — After a DB drop/recreate during restore, the old
  `asyncpg.Pool` and `DatabaseClient.pool` objects held dead connections.  Endpoints using
  `Depends(get_db_pool)` would fail until a container restart.  `_rebuild_pool()` in
  `backup_restore.py` now rebuilds both pools, and `dependencies.py` exposes `set_pool()` /
  `rebuild_pool()` so all pool references stay in sync.
- **Setup-restore leaves pools dead** — Same issue as above but in the first-run setup flow.
  `setup_api.py` now calls `rebuild_pool()` after pg_restore and syncs the backup_restore
  module's pool reference.
- **Post-restore dashboard shows stale data until next periodic tick** — After a successful
  restore (without self-restart), the dashboard displayed whatever was in the restored DB
  without an Ansible check to verify current host state.  `backup_restore.py` now accepts a
  `set_post_restore_callback()` wired by `app.py` to trigger an immediate Ansible check.
- **`/api/hosts` returns stale data after restore or long downtime** — If all hosts have
  `last_checked` older than 2× the refresh interval (i.e. at least one full check cycle was
  missed), the endpoint now auto-triggers a background Ansible check so the dashboard
  self-heals without requiring a manual refresh.
- **Frontend: fixed countdown timer on setup/restore completion** — Replaced hardcoded 5s/18s
  redirect timers with a `/health` polling loop that enables the "Sign In" button only after
  the backend is confirmed ready, preventing login attempts against a restarting backend.
- **K8s uninstall: cleanup Job requires `privileged: true`** — The busybox Job used
  `securityContext.privileged: true` which is blocked by many PodSecurityPolicies.  Changed to
  `runAsUser: 0` only — sufficient for hostPath file deletion.
- **K8s uninstall: hardcoded `/app-data` path** — All cleanup references assumed the default
  `/app-data` directory.  The uninstall now discovers the actual data directory from PV
  hostPath specs (falling back to `PATCHPILOT_DATA_DIR` env var, then `/app-data`).
- **K8s uninstall: cleanup Job races with postgres volume mount** — The cleanup Job could run
  while postgres still held its hostPath mount, causing `rm -rf` to fail or produce incomplete
  cleanup.  Postgres and frontend are now scaled to 0 replicas (and waited on) before the
  cleanup Job starts.  The backend stays alive to orchestrate the remaining steps.
- **Backup filename glob misses new naming format** — Retention, listing, download, upload,
  delete, and health endpoints all used `glob("patchpilot_backup_*.tar.gz")`.  Centralized
  into `_is_backup_file()` / `_list_backup_archives()` helpers that recognize both legacy
  (`patchpilot_backup_*`) and new (`patchpilot_*`) naming prefixes with `.tgz` or `.tar.gz`.
- **`/api/patch/status` requires auth** — Made this endpoint public (read-only) so the frontend
  can recover from WebSocket disconnects during long patch operations without requiring a
  re-auth handshake.
- **Frontend: nginx default page shows dashboard instead of login** — Changed `index` and
  `try_files` fallback from `index.html` to `login.html` in the k8s frontend nginx config.
- **macOS check fails with `'timeout_bin' is undefined` when mas enabled** — The "Warn if no
  timeout binary" task in `check-os-updates.yml` referenced `timeout_bin.stdout` instead of
  `timeout_bin_path`.  With `mas_enabled=false` the bug was hidden by short-circuit evaluation.

### Added
- **macOS system update detection and configurable install** — New `macos_system_updates_enabled`
  setting (default `false`).  When disabled, PatchPilot detects available macOS system updates
  and reports them as `macos-system` package type but does not attempt to install them.
  When enabled, non-control nodes get `softwareupdate -iaR` and control nodes get download-only.
- **macOS system update alerts** — Dashboard alerts now include an `info`-severity alert type
  for hosts with detected macOS system updates, with blue styling in the frontend.
- **Backup configuration panel** (Settings → Backup & Restore) — New UI card to view/change
  backup storage type (local / NFS), NFS server/share, and retention count.
- **`apt-get update` before patching** — Debian/Ubuntu patch runs now refresh the apt cache
  before applying updates.
- **Ansible `--forks 5` for check, `--forks 1` for patch** — Check playbook runs with 5 forks
  for faster parallel host checking.  Patch playbook uses 1 fork (serial).
- **Ansible explicit fact gathering with unreachable handling** — Replaced `gather_facts: yes`
  with explicit `setup` task with `ignore_unreachable: true`.
- **`HOSTSTATUS` parser in `ansible_runner.py`** — Recognizes `HOSTSTATUS:` debug lines.
- **`tags: always` on binary detection tasks** — `timeout_bin`, `brew_bin` tasks.
- **Configurable data directory for k8s** — `storage.dataDir` in config.
- **Expanded RBAC for k8s uninstall** — deployments, pods, jobs verbs.
- **`/api/settings/system-info` returns `install_mode`**.
- **Log ring buffer increased to 2000 entries** with noise filtering.
- **Web installer: credentials hidden in non-developer mode**.
- **Web installer: auto-opens deployed URL** after successful install.

### Changed
- **Backup filename format** — Changed from `patchpilot_backup_YYYYMMDD_HHMMSS.tar.gz` to
  `patchpilot_YYYYMMDD_<4hex>.tgz`.
- **Deferred initial check** — Replaced fixed 60s sleep with a poll loop.
- **Setup/restore file validation** — Accepts both `.tgz` and `.tar.gz` extensions.

---

## [0.9.6-alpha] — 2026-02-27 (patch 3 — macOS / mas fixes)

### Fixed
- **`mas upgrade` hangs forever during patch run** — Added `async` + `poll: 30` timeout.
- **Xcode auto-updated by default** — Added `mas_excluded_ids` setting (default Xcode).
- **`mas` path hardcoded to ARM path** — Runtime `command -v` probe for both architectures.
- **Silent skip when mas not installed** — Added explicit debug warning task.
- **brew path not architecture-aware** — Now selects correct prefix via `ansible_architecture`.

### Added
- **macOS / App Store settings section** — `mas_excluded_ids`, `mas_timeout_seconds` settings.

---

## [0.9.6-alpha] — 2026-02-27 (patch 2)

### Fixed
- **`users` table never created on fresh Docker install** — SQL now inlined in
  `run_auth_migration()`.
- **Restore applies wrong encryption key after backend restart** — Now uses
  `docker compose up -d backend` instead of `docker restart`.

---

## [0.9.6-alpha] — 2026-02-26

### Fixed
- **Delete-policy PVs stuck in `Failed` after uninstall** — Explicit `kubectl delete pv`.
- **Reinstall falsely pausing for node cleanup** — Excludes `patchpilot-backups` from check.
- **Uninstall cleanup Job deleting backup archives** — Added exclusion.
- **`patchpilot-backups` PV stuck `Released` blocking reinstall** — Clears `claimRef`.
- **crictl image cleanup** — Now runs automatically via SSH.

---

## [0.9.5-alpha] — 2026-02-26

### Added
- **Web-based Uninstaller** (Settings → Advanced → Danger Zone).
- **`backend/uninstall_api.py`** — Docker and K3s uninstall support.
- **`PACKAGE:` output in check playbook** — Populates packages table.
- **Phased update support** — Ubuntu phased packages forced through.

### Fixed
- **`become_password` with special characters** — JSON encoding.
- **False-positive "patched" detection** — Requires `changed:` exclusively.
- **Stale apt cache causing check/patch disagreement**.
- **Update Types chart always empty**.

---

## [0.9.4-alpha] — 2026-02-24

### Added
- **File upload for SSH keys in setup wizard**.
- **Hosts created during setup get default key**.
- **`seed-ansible` init container**.

### Fixed
- **Settings → Hosts 500 error on fresh install** — Column name mismatch.
- **Ansible playbooks missing from PVC** — Dockerfile copies `ansible/` to image.
- **SSH key `error in libcrypto`** — Normalize line endings, ensure trailing `\n`.
- **Default SSH key not resolved** — Inventory builder and test connection now resolve defaults.
- **Frontend API calls broken on `localhost`** — All API references use relative `/api` paths.
- **WebSocket URL** — Derives from `window.location`.
- **PVC `storageClassName` immutability error**.

---

## [0.9.3-alpha] — 2026-02-23

### Fixed
- **imagePullPolicy changed to `Always`**.

### Added
- `k8s/nuke-data.sh`.

---

## [0.9.2-alpha] — 2026-02-21

### Added
- **K3s / Kubernetes install path** — full native k3s deployment.
- **`k8s/install-config.yaml`** — single YAML config.
- **`k8s/install-k3s.sh`** — automated k3s installer.
- **`Dockerfile.frontend`** — separate frontend image.
- **Kubernetes manifest templates** (`k8s/templates/00–09`).
- **HSTS and security headers** via Traefik middleware.

---

## [2.0.0] — 2026-02-11

### Added
- Saved SSH Keys Library — store, reuse, upload, set defaults; AES-256 encrypted at rest.
- Real-time WebSocket patching progress.
- Single-host check API.
- Auto-reboot management.
- macOS system update and App Store detection.

---

**Legend:** Added · Changed · Deprecated · Removed · Fixed · Security
