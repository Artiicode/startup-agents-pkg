#!/usr/bin/env bash
set -euo pipefail

# Pull chat model(s)
docker exec -it $(docker ps --filter "name=ollama" --format "{{.ID}}" | head -n1) ollama pull qwen2.5:14b
docker exec -it $(docker ps --filter "name=ollama" --format "{{.ID}}" | head -n1) ollama pull llama3.1:8b

# Pull embedding model
docker exec -it $(docker ps --filter "name=ollama" --format "{{.ID}}" | head -n1) ollama pull nomic-embed-text
