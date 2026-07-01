#!/usr/bin/env sh
[ -f .env ] || cp .env.example .env
docker compose up --build
