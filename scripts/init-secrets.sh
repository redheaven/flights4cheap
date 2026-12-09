#!/bin/sh
# Creates ./secrets/<name> files for Docker secrets and moves any tokens still in .env into them.
# Safe to re-run: existing non-empty secret files are left alone.
set -eu
cd "$(dirname "$0")/.."

NAMES="TRAVELPAYOUTS_TOKEN SERPAPI_KEY TELEGRAM_BOT_TOKEN SMTP_PASSWORD GOOGLE_CLIENT_SECRET GITHUB_CLIENT_SECRET DISCORD_CLIENT_SECRET"
LINUX=0
[ "$(uname)" = "Linux" ] && LINUX=1

umask 077
mkdir -p secrets

for name in $NAMES; do
  file="secrets/$(echo "$name" | tr 'A-Z' 'a-z')"
  value=""
  if [ -f .env ]; then
    value=$(grep -E "^${name}=" .env | head -n 1 | cut -d= -f2- || true)
  fi
  if [ -n "$value" ]; then
    if [ -s "$file" ] || { [ -e "$file" ] && [ ! -w "$file" ]; }; then
      echo "skip $name: $file already set"
    else
      printf '%s' "$value" > "$file"
      echo "moved $name from .env to $file"
    fi
  fi
  if [ ! -e "$file" ]; then : > "$file"; fi
  # Keep each token in exactly one place.
  if [ -f .env ] && grep -qE "^${name}=" .env; then
    sed -i.bak "/^${name}=/d" .env && rm -f .env.bak
  fi
done

if [ "$LINUX" = 1 ]; then
  # The container runs as uid 10001: give it the files instead of opening them to everyone.
  sudo chown 10001:10001 secrets/*
  sudo chmod 400 secrets/*
else
  chmod 600 secrets/*
fi
# Daily database copies land here (mounted at /backups); Docker would create it root-owned and unwritable.
mkdir -p backups
if [ "$LINUX" = 1 ]; then
  sudo chown 10001:10001 backups
  sudo chmod 700 backups
fi
echo "secrets ready in $(pwd)/secrets, backups go to $(pwd)/backups"
