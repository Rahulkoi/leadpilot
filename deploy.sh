#!/bin/bash
set -e

echo "Building and deploying LeadPilot..."
docker-compose -f docker-compose.prod.yml build
docker-compose -f docker-compose.prod.yml up -d
echo "Waiting for database..."
sleep 5
docker-compose -f docker-compose.prod.yml exec backend alembic upgrade head
echo "LeadPilot is live!"
