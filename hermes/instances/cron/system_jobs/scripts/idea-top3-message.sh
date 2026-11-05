#!/usr/bin/env bash
# Deterministic Message producer; source truth remains in Idea Factory.
set -euo pipefail
exec python3 -m hermes.mock_job idea-top3-message
