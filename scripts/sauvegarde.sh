#!/usr/bin/env bash
# Sauvegarde la base par pg_dump (format custom), lancé dans le conteneur de la base.
# Réglages, par variables d'environnement :
#   OSM_COMPOSE      fichier compose (docker-compose.yml du projet)
#   OSM_SERVICE      service de la base (db)
#   OSM_BASE         base (POSTGRES_DB du conteneur)
#   OSM_UTILISATEUR  utilisateur PostgreSQL (POSTGRES_USER du conteneur)
#   OSM_DOSSIER      dossier des sauvegardes (~/sauvegardes-osm), un par base
set -euo pipefail
umask 077

racine=$(cd "$(dirname "$0")/.." && pwd)
compose=${OSM_COMPOSE:-$racine/docker-compose.yml}
service=${OSM_SERVICE:-db}
dossier=${OSM_DOSSIER:-$HOME/sauvegardes-osm}
JOURS=14

dans_la_base() {
    docker compose -f "$compose" exec -T "$service" "$@"
}

mkdir -p "$dossier"
fichier=$dossier/osm-$(date +%Y%m%d-%H%M%S).dump
partiel=$(mktemp "$dossier/.partiel-XXXXXX")
trap 'rm -f "$partiel"' EXIT
trap 'exit 1' HUP INT TERM

echec() {
    echo "Sauvegarde échouée : $1" >&2
    exit 1
}

# Les « $ » entre apostrophes sont lus dans le conteneur, pas ici.
dans_la_base sh -c \
    'exec pg_dump -Fc -U "${1:-${POSTGRES_USER:-postgres}}" "${2:-$POSTGRES_DB}"' \
    sh "${OSM_UTILISATEUR:-}" "${OSM_BASE:-}" > "$partiel" || echec "pg_dump a échoué."
[ -s "$partiel" ] || echec "le fichier est vide."
# Lit toute l'archive : un fichier coupé est refusé.
dans_la_base pg_restore -f /dev/null < "$partiel" || echec "le fichier est illisible."
mv "$partiel" "$fichier"

# Seulement après un succès : un échec n'efface aucune ancienne sauvegarde.
find "$dossier" -maxdepth 1 -type f -name 'osm-*.dump' -mtime +$((JOURS - 1)) -delete

echo "$fichier"
