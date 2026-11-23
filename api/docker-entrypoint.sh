#!/bin/sh
# Migrate and seed, then run the container command. Both steps log to stderr only.
set -eu

alembic upgrade head 1>&2
python -m app.seed 1>&2

exec "$@"
