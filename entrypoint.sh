#!/bin/sh
set -e

# Migrations + admin check in one process (one app start-up instead of two)
flask prepare

echo "Starting Gunicorn..."
exec gunicorn -c gunicorn.conf.py wsgi:app
