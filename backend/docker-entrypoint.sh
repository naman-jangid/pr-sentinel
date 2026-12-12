#!/bin/sh
# Apply database migrations, then start the given command.
set -eu
alembic upgrade head
exec "$@"
