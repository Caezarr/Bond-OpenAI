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

- `bond.create_phone_task` and the demo relay: a `null` `idempotency_key` was turned into the string `"None"`, so unrelated tasks shared one key (replayed or conflicted). Non-string keys are now rejected (`idempotency_required` on the MCP tool, `invalid_idempotency_key` in the task payload).
- `bond.create_phone_task`: a non-object `task_input` (e.g. a string) crashed into a JSON-RPC internal error and a list of pairs was silently accepted; it now returns `invalid_task`.
- Task policy: a non-string `language` (list or object) raised `TypeError` instead of `invalid_language`, and a non-string or blank `timezone` was accepted as is; it now returns `invalid_timezone`.

## [0.1.0] — 2026-08

### Added

- Local provider-neutral MCP phone actions (`bond.classify_task`, `bond.create_phone_task`, `bond.get_phone_task_status`, `bond.cancel_phone_task`).
- Fredo phone runtime path (Twilio + Deepgram) with consent, allowlist, and call caps.
- Bootstrap script, doctor CLI, and demo relay docs for jury / no-credential flows.
- Security policy and contributing guidelines.
