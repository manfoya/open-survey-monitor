#!/usr/bin/env bash
# Restaure une sauvegarde dans une base NOUVELLE, dans le conteneur de la base.
# Usage : restauration.sh FICHIER NOUVELLE_BASE
# Mêmes réglages que sauvegarde.sh : OSM_COMPOSE, OSM_SERVICE, OSM_UTILISATEUR.
set -euo pipefail

racine=$(cd "$(dirname "$0")/.." && pwd)
compose=${OSM_COMPOSE:-$racine/docker-compose.yml}
service=${OSM_SERVICE:-db}

echec() {
    echo "Restauration refusée ou échouée : $1" >&2
    exit 1
}

[ $# -eq 2 ] || echec "usage : $0 FICHIER NOUVELLE_BASE"
fichier=$1
base=$2
[ -f "$fichier" ] && [ -r "$fichier" ] || echec "fichier introuvable ou illisible : $fichier"
[[ $base =~ ^[a-z][a-z0-9_]{0,62}$ ]] ||
    echec "nom de base : des minuscules, des chiffres et « _ », une lettre en premier."

# Lance un outil PostgreSQL du conteneur avec le bon utilisateur.
outil() {
    local nom=$1
    shift
    docker compose -f "$compose" exec -T "$service" sh -c \
        'u=${1:-${POSTGRES_USER:-postgres}}; nom=$2; shift 2; exec "$nom" -U "$u" "$@"' \
        sh "${OSM_UTILISATEUR:-}" "$nom" "$@"
}

existe=$(outil psql -d postgres -Atc "SELECT 1 FROM pg_database WHERE datname = '$base'" < /dev/null) ||
    echec "la base de données ne répond pas."
[ -z "$existe" ] || echec "la base « $base » existe déjà. Choisissez un nom nouveau."
# createdb refuse aussi une base qui existe : elle ne sera jamais écrasée.
outil createdb "$base" < /dev/null || echec "la base « $base » n'a pas pu être créée."

if ! outil pg_restore -d "$base" --no-owner --single-transaction --exit-on-error < "$fichier"; then
    # La base vient d'être créée ici : elle est vide et peut être retirée.
    outil dropdb "$base" < /dev/null || true
    echec "le fichier n'a pas pu être restauré."
fi
echo "Base « $base » restaurée depuis $fichier."
