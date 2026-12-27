# CSWeb de test

CSWeb 8.1.6 officiel (PHP 8.1, MySQL 8), jetable et séparé de l'application. Il
n'écoute que sur `127.0.0.1:8083`. Tous ses mots de passe sont fictifs.

```sh
cd backend/tests/csweb
docker compose up -d --build                  # la première fois : quelques minutes
docker compose exec csweb php /preparer.php   # base, dictionnaire, comptes
cd ../.. && pytest tests/test_cspro_reel.py -s
docker compose -f tests/csweb/docker-compose.yml down
```

Sans ce serveur, `tests/test_cspro_reel.py` est ignoré. Les tests rapides
(`test_cspro_format.py`, `test_cspro_connecteur.py`) n'en ont pas besoin.

Ils utilisent des réponses enregistrées (`tests/exemples/csweb_reponses.json`).
Pour les refaire : `python -m tests.csweb.enregistrer` depuis `backend`.

Les fiches fictives (`tests/csweb_fictif.py`) sont écrites d'après le code officiel
de CSPro, pas saisies avec CSEntry : voir « à faire » dans `AGENTS.md`.

`tests/exemples/Household.dcf` vient de github.com/csprousers/examples
(« 1 - Data Entry/CAPI Census »).
