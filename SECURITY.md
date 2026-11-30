# Security policy

## Supported versions

ai-payment-reliability-engine is pre release. Only the latest commit on `main` is supported.

## Reporting a vulnerability

Please do not open a public issue for a security problem.

Report it through GitHub private vulnerability reporting: open the repository's Security tab and choose "Report a vulnerability".

Include what you found, the steps to reproduce it, and the version or commit. You should get a first reply within 7 days. This is a one person project, so fix times vary with severity.

## Scope

In scope: the FastAPI service (`pre/main.py`, `pre/api/`, `pre/auth.py`), the 5-layer agent loop and remediation dispatcher (`pre/`), the benchmark and faithfulness harness (`bench/`), the frontend (`frontend/`), and the CI configuration.

Out of scope: vulnerabilities in third party dependencies with no project specific impact (report those upstream), and outputs from external LLM providers or datasets you do not control.

## Handling of telemetry and credentials

This service processes incident alerts, telemetry, and LLM prompts, and accepts API credentials (`API_KEY`, `GROQ_API_KEY`, `SLACK_BOT_TOKEN`, `PAGERDUTY_ROUTING_KEY`) via environment variables. Treat real production telemetry and credentials as sensitive. Never commit `.env` files, real customer data, or production alerts to the repository or attach them to public issues.
