@echo off
docker compose run --rm -e DB_ENGINE=sqlite backend python manage.py test -v 2
