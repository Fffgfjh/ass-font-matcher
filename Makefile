.PHONY: help install test test-api test-web build compose-check up down scan

help:
	@echo "Targets: install test build compose-check up down scan"

install:
	python -m pip install -e "./apps/api[test]"
	npm --prefix apps/web ci

test: test-api test-web

test-api:
	python -m pytest apps/api/tests

test-web:
	npm --prefix apps/web run typecheck
	npm --prefix apps/web test

build:
	npm --prefix apps/web run build
	docker compose build

compose-check:
	docker compose config --quiet

up:
	docker compose up --build -d

down:
	docker compose down

scan:
	docker compose exec api fontmatcher scan --root /fonts
