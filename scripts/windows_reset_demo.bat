@echo off
if not exist .env copy .env.example .env
docker compose down -v --remove-orphans
docker compose up --build
