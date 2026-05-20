# Repository Guidelines

## Project Structure & Module Organization
This repository contains a small Python-based daily check-in automation for Longfor. Keep runnable scripts in `scripts/`, cron templates in `cron/`, tests in `tests/`, and operational notes in root-level Markdown files such as `daily-runbook.md`, `design-doc.md`, and `operation-log-*.md`. Runtime state belongs in `var/` and should not contain secrets.

Sensitive replay inputs live in the ignored local `proxy_data/` directory by default, for example `proxy_data/longfor-clock-request.json` and `proxy_data/longfor-page-info-request.json`. HAR files and extracted request JSON contain login state and risk-control tokens and must never be committed.

## Build, Test, and Development Commands
Use simple Python and shell commands:

- `python3 -m unittest discover -s tests` runs the test suite.
- `scripts/run_longfor_checkin.sh` manually runs the check-in wrapper.
- `scripts/check_longfor_cron_health.sh` manually runs the watchdog.
- `crontab cron/longfor-checkin.cron` installs the scheduled jobs.
- `crontab -l` verifies the current scheduled jobs.

## Coding Style & Naming Conventions
Prefer small, automation-friendly Python modules over large scripts. Keep CLI entry points explicit, use descriptive names, and keep shell wrappers POSIX-compatible because cron runs them through `/bin/sh`. Markdown should stay concise and task-oriented.

## Testing Guidelines
Put automated tests in `tests/` and name them after the behavior they verify. Cover request parsing, sign-in state detection, retry/error behavior, watchdog detection, and path-sensitive wrapper changes when practical.

## Commit & Pull Request Guidelines
Use short imperative commit messages such as `fix: make check-in scripts relocatable` or `docs: update cron runbook`. PRs should include the operational scenario changed, commands used for validation, and any cron/manual-run output that matters.
