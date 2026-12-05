#!/bin/sh
set -e
mkdir -p "${DATA_DIR:-.}/media"
python manage.py migrate --noinput
exec gunicorn core.wsgi:application --bind "0.0.0.0:${PORT:-8000}" --workers 2 --timeout 60
