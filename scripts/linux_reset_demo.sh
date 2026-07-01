#!/usr/bin/env sh
set -eu
[ -f .env ] || cp .env.example .env
docker compose down -v --remove-orphans
docker compose up --build
