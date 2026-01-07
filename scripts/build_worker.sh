#!/usr/bin/env bash
set -euo pipefail
docker build -t agentos-agent-worker:dev ./agent_worker
