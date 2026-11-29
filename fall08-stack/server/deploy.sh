#!/usr/bin/env bash
# Stand dieses Ordners auf den Server bringen und neu starten (Daten in der DB bleiben erhalten).
#   SERVER=root@<server-ip> server/deploy.sh    (Zielserver steht bewusst nicht im öffentlichen Repo)
#   SERVER=root@<DOMAIN_IPV6> SSH_OPTS='-o HostKeyAlias=<server-ip>' server/deploy.sh   # über IPv6
# Die .env auf dem Server wird nicht überschrieben (Vorlage: .env.server im Stack-Ordner).
set -euo pipefail
cd "$(dirname "$0")/.."
SERVER=${SERVER:?"Zielserver fehlt: SERVER=root@<server-ip> server/deploy.sh"}
rsync -e "ssh ${SSH_OPTS:-}" -az --delete --exclude .env --exclude .env.server --exclude .claude --exclude benchmark-laeufe --exclude __pycache__ --exclude .DS_Store ./ "$SERVER:/opt/fall08/stack/"
ssh ${SSH_OPTS:-} "$SERVER" 'cd /opt/fall08/stack && docker compose -f docker-compose.yml -f server/docker-compose.server.yml up -d --build --wait && docker image prune -f >/dev/null'
