.PHONY: up down logs test seed format
up:
	docker compose up --build

down:
	docker compose down

logs:
	docker compose logs -f

test:
	docker compose run --rm -e DB_ENGINE=sqlite backend python manage.py test

seed:
	docker compose exec backend python manage.py seed_demo
