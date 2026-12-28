# Déploiement sur un serveur

L'application est faite de quatre programmes :

| Programme | Rôle | Écoute |
|---|---|---|
| PostgreSQL | la seule base | interne |
| API (FastAPI) | toutes les règles et les droits | `127.0.0.1:8000` |
| Synchro (`python -m app.worker`) | lit les sources ; **un seul exemplaire** | rien |
| Interface (Next.js) | les pages ; seule à appeler l'API | `127.0.0.1:3000` |

Seule l'interface est ouverte au public, derrière nginx.

**HTTPS est obligatoire.** En production, le cookie de session n'est envoyé qu'en HTTPS :
sur une adresse `http://` (par exemple `http://<adresse IP>:3000`), la page de connexion
s'affiche mais la connexion ne tient pas. Seul `http://localhost`, sur le serveur
lui-même, fait exception. Il faut donc un nom de domaine et un certificat (voir plus bas).

## Avec Docker

Prérequis : Docker et Docker Compose
([documentation officielle](https://docs.docker.com/engine/install/)).

### Les réglages

À la racine du dépôt, un fichier `.env`, **jamais dans Git** :

```sh
POSTGRES_PASSWORD=   # openssl rand -hex 32 (il entre dans une adresse : pas de @ ni de /)
SECRET_KEY=          # openssl rand -hex 32
SOURCE_SECRET_KEY=   # openssl rand -hex 32, différente de SECRET_KEY
FIRST_USER_USERNAME= # le premier compte, un admin
FIRST_USER_PASSWORD= # 8 caractères minimum, 72 octets maximum
```

- `SECRET_KEY` signe les sessions. `SOURCE_SECRET_KEY` chiffre les identifiants des
  sources : la perdre oblige à les ressaisir.
- `FIRST_USER_*` ne sert que tant qu'aucun compte admin n'existe. Une fois connecté,
  changez ce mot de passe au portail, puis videz ces deux lignes.
- Facultatif : `FRONTEND_PORT` et `BACKEND_PORT`, sous la forme `127.0.0.1:3000`.

### Lancer

```sh
docker compose up -d --build
docker compose ps        # db, backend, worker et frontend doivent tourner
docker compose logs -f   # en cas de souci
```

Le backend applique les migrations et crée le premier compte à son démarrage.

### Mettre à jour

```sh
git pull
docker compose up -d --build
```

Les données restent dans le volume PostgreSQL. `docker compose down -v` les efface.

Une installation qui a servi l'ancienne application : si ses tables ont des lignes, ou si un
compte a encore un `role`, la migration s'arrête sans rien changer et le journal du
`backend` dit ce qui reste. Sauvegarder la base avant de les vider.

## Sans Docker

Prérequis : Python 3.12, Node.js 22, PostgreSQL 15.

Créez une base et son utilisateur, avec un mot de passe à vous :

```sh
sudo -u postgres createuser --pwprompt survey_user
sudo -u postgres createdb --owner survey_user open_survey_monitor
```

Le backend :

```sh
cd backend
python3.12 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env               # puis remplir DATABASE_URL, les clés et FIRST_USER_*
set -a; . ./.env; set +a
alembic upgrade head
python -m scripts.initial_data     # avant uvicorn : crée le premier compte admin
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

La synchro, à part, avec les mêmes réglages (un seul exemplaire) :

```sh
python -m app.worker
```

L'interface :

```sh
cd frontend
npm ci
npm run build
API_URL=http://127.0.0.1:8000/api/v1 npm start -- --port 3000 --hostname 127.0.0.1
```

`npm start` lance le serveur construit (réglage « standalone »). Pour que les trois
programmes redémarrent avec la machine, confiez-les à systemd ou à un outil équivalent.

## nginx et HTTPS

```sh
sudo apt install nginx certbot python3-certbot-nginx
sudo cp nginx.conf.example /etc/nginx/sites-available/open-survey-monitor
sudo nano /etc/nginx/sites-available/open-survey-monitor   # mettre votre nom de domaine
sudo ln -s /etc/nginx/sites-available/open-survey-monitor /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
sudo certbot --nginx -d suivi.exemple.org                  # votre nom de domaine
```

Certbot ajoute le certificat, la redirection vers HTTPS et le renouvellement. L'API n'est
pas exposée : le navigateur ne lui parle jamais.

## Sauvegarder

`scripts/sauvegarde.sh` lance `pg_dump` (format custom) dans le conteneur de la base et
écrit un fichier `osm-AAAAMMJJ-HHMMSS.dump`, lisible par son propriétaire seul. En cas
d'échec, il finit avec un code d'erreur, ne laisse pas de fichier incomplet et n'efface
rien. Après un succès, les sauvegardes de 14 jours et plus sont effacées.

| Variable | Sans elle |
|---|---|
| `OSM_COMPOSE` | le `docker-compose.yml` du dépôt |
| `OSM_SERVICE` | `db` |
| `OSM_BASE` | la base du conteneur (`POSTGRES_DB`) |
| `OSM_UTILISATEUR` | l'utilisateur du conteneur (`POSTGRES_USER`) |
| `OSM_DOSSIER` | `~/sauvegardes-osm` (un dossier par base) |

### Chaque nuit

Dans la crontab d'un utilisateur qui peut lancer Docker (`crontab -e`) :

```cron
MAILTO=vous@exemple.org
0 2 * * * cd /chemin/open-survey-monitor && ./scripts/sauvegarde.sh > /dev/null
```

Lancez d'abord la commande à la main et vérifiez qu'un fichier apparaît. En cas d'échec,
cron envoie le message à `MAILTO` si la machine sait envoyer des courriels : sinon,
regardez régulièrement la date du dernier fichier.

### Copier hors du serveur

Un disque perdu emporte la base et ses sauvegardes. Depuis une autre machine, chaque jour :

```sh
rsync -a utilisateur@serveur:sauvegardes-osm/ ~/copies-osm/
find ~/copies-osm -name 'osm-*.dump' -mtime +13 -delete
```

Ces fichiers contiennent les données des enquêtes : gardez-les sur une machine protégée.

**Une enquête supprimée reste dans les sauvegardes jusqu'à 14 jours.** Plus longtemps si
les sauvegardes échouent (rien n'est alors effacé) ou si les copies sont gardées
davantage.

### Garder `.env` à part

La sauvegarde ne contient pas le fichier `.env`. Gardez-en une copie séparée des
sauvegardes (gestionnaire de mots de passe, coffre). **Sans la même `SOURCE_SECRET_KEY`,
les identifiants des sources enregistrés sont perdus** : il faut les ressaisir un par un.

## Restaurer

`scripts/restauration.sh FICHIER NOUVELLE_BASE` restaure toujours dans une base nouvelle :
il refuse une base qui existe, et n'écrase donc rien. Le nom de la base s'écrit en
minuscules, chiffres et `_`.

1. Sur un serveur neuf, installer le dépôt et remettre le fichier `.env`.
2. Arrêter ce qui écrit, et démarrer la base seule :

   ```sh
   docker compose stop frontend backend worker
   docker compose up -d db
   ```

3. Restaurer (attendre quelques secondes si la base démarre) :

   ```sh
   ./scripts/restauration.sh ~/sauvegardes-osm/osm-AAAAMMJJ-HHMMSS.dump osm_restauree
   ```

4. Dans `.env`, ajouter ou changer `POSTGRES_DB=osm_restauree`.
5. Relancer : `docker compose up -d`. Les migrations plus récentes que la sauvegarde
   s'appliquent au démarrage.
6. Vérifier la connexion, les enquêtes, puis `/sante`. L'ancienne base reste dans le
   serveur PostgreSQL : ne la retirer qu'après ces vérifications.

Faites un essai de restauration de temps en temps : c'est la seule preuve qu'une
sauvegarde sert.

## Surveiller

`https://suivi.exemple.org/sante`, sans connexion, répond **200** si l'API, la base et le
processus de synchro répondent, et **503** sinon, en quelques secondes et sans détail.
Elle n'écrit rien.

Faites-la appeler toutes les quelques minutes **depuis une autre machine** (un service de
surveillance, ou cron) : un serveur éteint ne prévient pas lui-même.

```cron
MAILTO=vous@exemple.org
*/5 * * * * curl -fsS -o /dev/null --max-time 10 https://suivi.exemple.org/sante
```

Un processus de synchro figé mais toujours connecté à la base compte comme présent :
l'avis « La synchro automatique est en retard » de l'application le signale.

## Portail de démonstration

Une installation à part, où un visiteur choisit un rôle (directrice, superviseur,
contrôleuse ou agent) sans compte ni mot de passe. Les données sont fictives et rien ne
peut être modifié. Le mode s'active avec `DEMO=1` : l'API refuse alors de démarrer si le
nom de sa base ne finit pas par `_demo`. **Ne mettez jamais `DEMO=1` sur une installation
réelle.**

À la racine du dépôt, un fichier `.env.demo`, jamais dans Git, avec des valeurs différentes
de celles de l'installation réelle :

```sh
DEMO_POSTGRES_PASSWORD=   # openssl rand -hex 32
DEMO_SECRET_KEY=          # openssl rand -hex 32
DEMO_SOURCE_SECRET_KEY=   # openssl rand -hex 32, différente de DEMO_SECRET_KEY
```

Puis :

```sh
docker compose --env-file .env.demo -f docker-compose.demo.yml up -d --build
docker compose --env-file .env.demo -f docker-compose.demo.yml ps   # db, backend, frontend
```

L'interface écoute sur `127.0.0.1:3100` (`DEMO_FRONTEND_PORT` pour changer). Donnez-lui son
propre nom de domaine, avec un second bloc nginx copié de `nginx.conf.example` où
`proxy_pass` vise `http://127.0.0.1:3100`, puis un certificat (section précédente).

### Remise à zéro chaque nuit

Les fiches vont jusqu'au jour même : sans remise à zéro, elles vieillissent. Dans la
crontab d'un utilisateur qui peut lancer Docker (`crontab -e`), avec le vrai chemin :

```cron
MAILTO=vous@exemple.org
0 3 * * * cd /chemin/open-survey-monitor && docker compose --env-file .env.demo -f docker-compose.demo.yml exec -T backend python -m app.demo --recommencer > /dev/null
```

- Choisissez une heure où il est déjà le jour voulu à Porto-Novo (UTC+1), avant 8 h.
- La commande dure quelques secondes, pendant lesquelles le portail est incomplet. Les
  visites en cours sont fermées, et la page de connexion l'explique.
- En cas d'échec, elle finit avec un code d'erreur et un message, que cron envoie à
  `MAILTO` si la machine sait envoyer des courriels. La relancer suffit à réparer la base.
- Elle refuse toute base dont le nom ne finit pas par `_demo`, et tout environnement sans
  `DEMO=1`.

Redémarrer le backend refait aussi les données.

## Relier une source CSPro

Au portail admin, « Régler la source » demande l'adresse de CSWeb (en `https://`), le nom
du dictionnaire, et un compte CSWeb réservé à l'application, qui ne peut que lire ce
dictionnaire et ses données. CSPro 8 est nécessaire.

## Essayer sur un téléphone

Ceci sert à essayer, avec des données fictives, en mode développement et sur votre réseau
local : la version construite demande HTTPS.

1. Le téléphone et l'ordinateur sont sur le même réseau Wi-Fi.
2. Trouvez l'adresse de l'ordinateur sur ce réseau (`ip -4 addr`), par exemple
   `192.168.1.20`.
3. Lancez l'interface avec **cette adresse**, pas `0.0.0.0` :
   `npm run dev -- --hostname 192.168.1.20`.
4. Sur le téléphone, et sur l'ordinateur, ouvrez `http://192.168.1.20:3000`.

L'API reste sur `127.0.0.1:8000`. Si la page ne répond pas, ouvrez le port 3000 dans le
pare-feu de l'ordinateur, le temps de l'essai.
