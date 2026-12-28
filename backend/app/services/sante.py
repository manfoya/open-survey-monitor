"""
La base et le processus de synchro répondent-ils ? Lecture seule, en quelques secondes
au plus, même si la base est bloquée.
"""

import asyncio
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool

from app.core.database import engine
from app.core.demo import demo_active
from app.worker import CLE_VERROU

DELAI_SECONDES = 2.5

# Une connexion à part, aux délais courts : ni la réserve de l'application ni une
# connexion ancienne ne peuvent faire attendre.
_moteur = create_engine(
    engine.url,
    poolclass=NullPool,
    connect_args={
        "connect_timeout": 2,
        "tcp_user_timeout": 3000,
        "options": "-c statement_timeout=2000",
    },
)
# Une seule vérification à la fois : des appels répétés n'empilent pas les connexions.
_executeur = ThreadPoolExecutor(max_workers=1, thread_name_prefix="sante")
_en_cours = None

_VERROU_DU_WORKER = """
    SELECT count(*) > 0 FROM pg_locks
    WHERE locktype = 'advisory' AND granted AND classid = 0 AND objid = :cle AND objsubid = 1
    AND database = (SELECT oid FROM pg_database WHERE datname = current_database())
"""


def _verifier() -> bool:
    with _moteur.connect() as conn:
        # Une table de l'application, pour voir aussi un schéma absent ou verrouillé.
        conn.execute(text("SELECT id FROM users LIMIT 1"))
        # En démonstration, il n'y a pas de processus de synchro.
        return demo_active() or conn.execute(text(_VERROU_DU_WORKER), {"cle": CLE_VERROU}).scalar()


async def tout_repond() -> bool:
    global _en_cours
    if _en_cours is None or _en_cours.done():
        _en_cours = _executeur.submit(_verifier)
    attente = asyncio.wrap_future(_en_cours)
    # wait, et non wait_for : la vérification partagée n'est pas annulée.
    finis, _ = await asyncio.wait([attente], timeout=DELAI_SECONDES)
    return bool(finis) and attente.exception() is None and attente.result()
