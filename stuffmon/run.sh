#!/usr/bin/with-contenv bashio
bashio::log.info "Starting StuffMon on port 8099 (data in /data/stuffmon.json)"
export DATA_DIR=/data
export EXPIRING_SOON_DAYS="$(bashio::config 'expiring_soon_days')"
exec python3 /app/server.py
