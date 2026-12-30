# Changelog

All notable changes to Bond-OpenAI are documented here.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project aims to follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- Keep-a-Changelog skeleton for release notes.

### Changed

- Expanded French README (README.fr.md) to match English version coverage: product flow, MCP tools, environment variables, safety defaults, local demo, support, project goals, and runtime boundary sections.

### Fixed

- `bond.get_phone_task_status` and `bond.cancel_phone_task`: a missing, blank, or non-string `call_id` was coerced with `str()` and returned `not_found`; they now return `invalid_call_id`.
- Twilio REST `place_call` / `hangup` / `get_status`: carrier HTTP had no deadline and could hang the MCP forever; they now time out after 15 seconds.
- Settings: blank env values such as `FREDO_PORT=` (common in dotenv templates) crashed integer parsing, and empty `FREDO_HOST` bound every interface; blank values now apply the documented defaults.
- Media stream: a late Twilio media session or `finish_demo` callback overwrote terminal states (`cancelled`, `failed`, …) with `in_progress` / `completed`; terminal rows are now left unchanged, matching status callbacks.
- Task store: `sqlite3` connections used as context managers were never closed, leaking file descriptors; write paths now use autocommit plus explicit `BEGIN IMMEDIATE` / `COMMIT` / `ROLLBACK`.
- Policy: non-positive `max_duration_seconds` (including `0`, negatives, and `bool`) was accepted; `Policy` now fail-closes with `invalid_max_duration`.
- Twilio signature checks: empty or whitespace `auth_token`, URL, or signature reached `RequestValidator`; they now return `False` first.
- `tools/call`: a non-object `params` or `arguments` value (string, list, number) raised `AttributeError` instead of JSON-RPC `-32602` Invalid params.
- `bond.classify_task`: a non-string `task_text` (for example a list) was coerced with `str()` and could be classified as `phone_call`; it now returns `invalid_task`.
- Voice agent `finish_demo`: non-object JSON arguments crashed before a function response was sent, and invalid JSON hung up the call with empty fields. Unusable payloads now return `invalid_arguments` without hanging up.
- `FREDO_PORT`: values outside 1–65535 (including `0` and `65536`) were accepted and only failed at bind time; `Settings.from_env` now rejects them.
- Demo relay: validation failures such as a string or null `task` body were returned as HTTP 409 Conflict; they now return 400. Confirmation, idempotency and busy conflicts stay 409.
- `bond.create_phone_task` and the demo relay: a `null` `idempotency_key` was turned into the string `"None"`, so unrelated tasks shared one key (replayed or conflicted). Non-string keys are now rejected (`idempotency_required` on the MCP tool, `invalid_idempotency_key` in the task payload).
- `bond.create_phone_task`: a non-object `task_input` (e.g. a string) crashed into a JSON-RPC internal error and a list of pairs was silently accepted; it now returns `invalid_task`.
- Task policy: a non-string `language` (list or object) raised `TypeError` instead of `invalid_language`, and a non-string or blank `timezone` was accepted as is; it now returns `invalid_timezone`.

## [0.1.0] — 2026-08

### Added

- Local provider-neutral MCP phone actions (`bond.classify_task`, `bond.create_phone_task`, `bond.get_phone_task_status`, `bond.cancel_phone_task`).
- Fredo phone runtime path (Twilio + Deepgram) with consent, allowlist, and call caps.
- Bootstrap script, doctor CLI, and demo relay docs for jury / no-credential flows.
- Security policy and contributing guidelines.
