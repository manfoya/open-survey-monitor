"""
Les scripts de sauvegarde et de restauration, sur le PostgreSQL de test. Ignorés si
« docker compose » n'atteint pas son service db_test.
"""

import os
import shutil
import stat
import subprocess
import time

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

from tests.conftest import BACKEND_DIR, TEST_DATABASE_URL
from tests import fabriques

RACINE = BACKEND_DIR.parent
COMPOSE = str(RACINE / "docker-compose.test.yml")
URL = make_url(TEST_DATABASE_URL)
COPIE = "osm_restauration_test"


@pytest.fixture(scope="module")
def conteneur():
    essai = ["docker", "compose", "-f", COMPOSE, "exec", "-T", "db_test", "psql", "-U",
             "postgres", "-d", "postgres", "-Atc", "SELECT 1"]
    if URL.port != 5433 or not shutil.which("docker") or subprocess.run(
        essai, capture_output=True, stdin=subprocess.DEVNULL, timeout=60
    ).returncode:
        pytest.skip("Le service db_test de docker-compose.test.yml n'est pas accessible.")


@pytest.fixture
def lancer(conteneur, tmp_path):
    def _lancer(script, *args, **reglages):
        env = {
            **os.environ, "OSM_COMPOSE": COMPOSE, "OSM_SERVICE": "db_test",
            "OSM_BASE": URL.database, "OSM_DOSSIER": str(tmp_path), **reglages,
        }
        return subprocess.run(
            [str(RACINE / "scripts" / script), *args], env=env, capture_output=True,
            text=True, stdin=subprocess.DEVNULL, timeout=120,
        )

    yield _lancer
    # Des copies de la base ne doivent pas rester dans le dossier temporaire.
    for fichier in tmp_path.glob("*.dump"):
        fichier.unlink()


@pytest.fixture
def sans_copie(database):
    serveur = create_engine(URL.set(database="postgres"), isolation_level="AUTOCOMMIT")

    def effacer():
        with serveur.connect() as conn:
            conn.execute(text(f"DROP DATABASE IF EXISTS {COPIE}"))

    effacer()
    yield
    effacer()
    serveur.dispose()


def lignes(base):
    moteur = create_engine(URL.set(database=base))
    with moteur.connect() as conn:
        resultat = {
            table: conn.execute(text(f"SELECT count(*) FROM {table}")).scalar()
            for table in inspect(moteur).get_table_names()
        }
    moteur.dispose()
    return resultat


def ancien(dossier, nom, jours):
    fichier = dossier / nom
    fichier.write_text("ancienne")
    date = time.time() - jours * 86_400 - 60
    os.utime(fichier, (date, date))
    return fichier


def test_backup_then_restore_keeps_every_row(db, lancer, sans_copie, tmp_path):
    objet = fabriques.enquete(db)
    chef = fabriques.membre(db, objet, "chef", 1)
    fabriques.soumission(db, objet, "f1", chef)
    db.close()
    garde = ancien(tmp_path, "osm-garde.dump", 13)
    perime = ancien(tmp_path, "osm-perime.dump", 14)
    autre = ancien(tmp_path, "notes.txt", 100)

    sauvegarde = lancer("sauvegarde.sh")

    assert sauvegarde.returncode == 0, sauvegarde.stderr
    fichier = sauvegarde.stdout.strip().splitlines()[-1]
    assert stat.S_IMODE(os.stat(fichier).st_mode) == 0o600
    assert (garde.exists(), perime.exists(), autre.exists()) == (True, False, True)

    restauration = lancer("restauration.sh", fichier, COPIE)

    assert restauration.returncode == 0, restauration.stderr
    attendu = lignes(URL.database)
    assert attendu["soumissions"] == 1
    assert lignes(COPIE) == attendu

    refus = lancer("restauration.sh", fichier, COPIE)
    assert refus.returncode != 0 and "existe déjà" in refus.stderr
    assert lignes(COPIE) == attendu


def test_a_failed_backup_leaves_nothing_and_deletes_nothing(database, lancer, tmp_path):
    perime = ancien(tmp_path, "osm-perime.dump", 30)

    resultat = lancer("sauvegarde.sh", OSM_BASE="base_absente_test")

    assert resultat.returncode != 0
    assert list(tmp_path.iterdir()) == [perime]


def test_a_damaged_file_is_not_restored_and_no_base_is_left(database, lancer, sans_copie, tmp_path):
    fichier = tmp_path / "abime.dump"
    fichier.write_text("ceci n'est pas une sauvegarde")

    resultat = lancer("restauration.sh", str(fichier), COPIE)

    assert resultat.returncode != 0
    with pytest.raises(Exception, match="does not exist"):
        lignes(COPIE)


@pytest.mark.parametrize("nom", ["Majuscule", "a'; DROP DATABASE postgres; --", "-x", ""])
def test_the_new_name_is_checked(database, lancer, tmp_path, nom):
    fichier = tmp_path / "x.dump"
    fichier.write_text("x")

    resultat = lancer("restauration.sh", str(fichier), nom)

    assert resultat.returncode != 0 and "nom de base" in resultat.stderr
