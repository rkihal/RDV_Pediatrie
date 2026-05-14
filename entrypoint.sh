#!/bin/sh
set -e

echo "Running database initialization..."
python init_db.py

echo "Starting application..."
exec "$@"
