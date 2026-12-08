#!/bin/bash
set -e

echo "Starting backend initialization..."

# Wait a moment for any file system to be ready
sleep 2

# Initialize database if needed
echo "Checking/initializing database..."
python scripts/init_db.py

echo "Database ready!"

# Start gunicorn
echo "Starting gunicorn on port ${PORT:-5000}..."
exec gunicorn --bind 0.0.0.0:${PORT:-5000} --workers 4 --timeout 120 run:app
