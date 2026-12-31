# AthenOp shortcuts. Everything also works through ./start.sh.
.PHONY: up check test lint format reset down clean

up:            ## install, migrate, seed and serve website + app
	./start.sh

check:         ## install and run the whole test suite
	./start.sh --check

test:
	.venv/bin/python -m pytest

lint:
	.venv/bin/ruff check .

format:
	.venv/bin/ruff format .

reset:         ## reset the fictional demo data
	DJANGO_SETTINGS_MODULE=config.settings.local PYTHONPATH=shared .venv/bin/python backend/manage.py seed_demo --reset --with-platform-admin

down:
	-pkill -f "manage.py runserver"; -pkill -f "uvicorn athenop_app.asgi"

clean:
	rm -rf backend/var/static backend/var/private_documents backend/var/db.sqlite3 .pytest_cache .ruff_cache
