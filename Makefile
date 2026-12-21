.PHONY: up test backend-test frontend-build

up:
	docker compose up --build

backend-test:
	cd backend && python -m pytest

frontend-build:
	cd frontend && npm run build
