# Architecture cible : Open Survey Monitor

Ce document fixe les décisions prises pour la refonte. Il sert de référence à chaque étape.
En cas de contradiction entre le code actuel et ce document, c'est ce document qui compte.
Si un point n'est pas décidé ici, demander avant de coder.

## 1. But

Suivre des enquêtes de terrain venant d'outils différents (CSPro, Kobo, puis d'autres), avec les mêmes contrôles, quotas, cartes et tableaux de bord pour toutes.

## 2. Mots utilisés

- **Source** : l'outil qui collecte les données (CSPro, Kobo...).
- **Connecteur** : le code qui lit une source et traduit ses données dans le format commun.
- **Soumission** : un questionnaire reçu.
- **Niveau** : une position dans la hiérarchie d'une enquête (ex. Directeur, Superviseur, Enquêteur).
- **Membre** : une personne qui participe à une enquête, à un niveau donné.

## 3. Règles de base

1. Une enquête a une seule source.
2. L'application gère plusieurs enquêtes en même temps, sans jamais mélanger leurs données.
3. L'application lit les sources et n'y écrit jamais.
4. Le coeur (contrôles, quotas, statistiques) ne contient rien de propre à Kobo ou à CSPro.
5. Une seule base PostgreSQL pour toute l'application.
6. Aucun mot de passe, jeton ou clé dans le dépôt, ni en clair dans la base.

## 4. Admin et hiérarchie

### Admin
- C'est un compte à part, hors hiérarchie, avec son propre portail.
- Il crée les enquêtes, les comptes et les connexions aux sources, et nomme les responsables principaux.
- Il ne voit pas les données des enquêtes : ni soumissions, ni carte, ni statistiques, ni quotas.
- Un compte admin ne peut jamais être membre d'une enquête.
- Une personne qui a les deux fonctions a deux comptes, avec deux identifiants. Elle se déconnecte de l'un pour utiliser l'autre.

### Mots de passe et jetons
- Un mot de passe fait 8 caractères minimum et 72 octets maximum, partout où on en crée un.
- Changer un mot de passe rend invalides les jetons déjà émis pour ce compte.
- Chacun, admin compris, change le sien (`POST /api/v1/auth/mot-de-passe`, page « Mon compte ») en donnant l'actuel. Les autres sessions sont fermées ; la demande rend un nouveau jeton pour celle-ci. Un mot de passe actuel faux compte comme un essai de connexion raté, sur le même compteur. Pour un admin, l'historique le note.
- Essais ratés ralentis par identifiant, existant ou non : au cinquième d'affilée, attente de 2 secondes, doublée ensuite, 60 au plus. Un essai refusé ne l'allonge pas. Un appareil qui a déjà réussi à se connecter à ce compte (jeton `appareil`) a son propre compteur : un inconnu ne le bloque pas.

### Identifiants et textes saisis
- Identifiant : 3 à 30 caractères, lettres sans accent, chiffres, point, tiret, tiret bas, une lettre en premier. Enregistré en minuscules, comparé sans les majuscules. Les comptes plus anciens restent valables.
- Noms, titres, messages, motifs : `services/textes.py` refuse un texte sans lettre ni chiffre visible et retire les caractères invisibles aux deux bouts.

### Comptes et historique
- Un admin ne désactive ni ne supprime son propre compte, ce qui garde toujours un admin actif.
- Un compte ne se supprime que si aucune ligne de la base ne le désigne. Les admins créés avant l'historique se gardent.
- `trace_admin` note chaque action d'admin (noms recopiés, jamais de mot de passe ni de valeur de la source). Aucune route ne la modifie.

### Niveaux
- Chaque enquête définit ses propres niveaux : 2 à 5, avec des noms libres.
- La position 1 est le responsable principal. C'est lui qui définit les niveaux, ou l'admin depuis son portail.
- Un niveau peut être renommé à tout moment. Il ne peut pas être supprimé tant qu'il a des membres.
- **Le code ne teste jamais le nom d'un niveau.** Il utilise la position et les droits.

### Droits d'un niveau (liste fixe)
| Droit | Effet |
|---|---|
| `collecter` | Peut avoir un code agent et des soumissions. Il n'est pas nécessaire pour recevoir un objectif de quota |
| `voir_details_controles` | Voit la raison d'une validité : contrôles, problèmes acceptés et motifs. Sans lui, on voit seulement la validité |
| `evaluer_soumissions` | Valide les soumissions `a_evaluer`, rejette les soumissions `a_evaluer` ou `invalide`, des membres placés sous lui |
| `valider_invalides` | Valide malgré tout une soumission `invalide` d'un membre placé sous lui, avec un motif |
| `rejeter_valides` | Rejette une soumission d'un membre placé sous lui dont tous les contrôles sont bons |
| `gerer_membres` | Ajoute et modifie des membres |
| `gerer_quotas` | Crée les quotas et fixe les objectifs des personnes placées sous soi ; le niveau 1 fixe ceux de tous (section 12) |
| `gerer_zones` | Crée les zones et les affecte aux personnes placées sous soi ; le niveau 1 peut aussi s'affecter lui-même. Une zone affectée à quelqu'un d'autre n'est modifiée que par son supérieur |
| `gerer_regles` | Modifie les règles de contrôle et les variables |
| `envoyer_messages` | Envoie des messages dans l'enquête |
| `exporter_fiches` | Exporte en Excel les fiches qu'il peut voir. Décoché par défaut |

Un message du serveur nomme un droit comme l'interface (« Gérer les membres »), jamais par son nom technique.

Le niveau 1 a tous les droits. Pour les autres niveaux, c'est le responsable principal ou l'admin qui coche les droits. **Exception** : seul le responsable principal accorde ou retire `exporter_fiches`. L'admin le voit, et ses autres changements passent s'il le laisse tel quel ; créer ou modifier un niveau en le changeant lui est refusé (403).

### Responsable principal
- Une enquête n'a qu'un seul responsable principal actif (non retiré).
- L'admin le nomme. S'il y en a déjà un, il est remplacé en une seule opération : l'ancien est marqué retiré (jamais effacé) et ses subordonnés directs passent sous le nouveau.
- Si le nouveau est déjà membre, il est promu et garde ses subordonnés.

### Retrait d'un membre
- Retirer un membre ne supprime jamais sa ligne : on remplit `retire_le`.
- Un membre retiré n'a plus accès à l'enquête, ne compte plus pour `multi_enquetes` et ne bloque plus la suppression de son chef.
- Son code agent reste réservé. S'il revient, la même ligne est réactivée.
- Un niveau utilisé par un membre, même retiré, ne peut pas être supprimé.
- On ne retire pas un membre qui a des subordonnés.

### Code agent
- Un code agent est refusé à un niveau qui n'a pas le droit `collecter`.
- Ce droit ne peut pas être retiré tant que des membres de ce niveau, même retirés, ont un code.

- Si un code a déjà des soumissions, on ne peut ni le changer, ni l'effacer, ni le donner à quelqu'un d'autre. Seul le responsable principal peut passer outre, avec une confirmation explicite, et la réponse indique combien de soumissions sont concernées. Un code sans soumission reste modifiable par son détenteur.
- Une soumission appartient toujours au membre qui détient actuellement son code, même retiré. Sans détenteur, elle n'a pas de membre.

### Statut d'une enquête
- Seul l'admin change le statut : `preparation` vers `active` ou `terminee` (enquête abandonnée), `active` vers `terminee`, et `terminee` vers `active` (réouverture). Il n'y a pas de retour à `preparation`.
- Pour activer ou rouvrir une enquête, il faut au moins 2 niveaux et un responsable principal actif, dont le compte est actif.
- Une enquête terminée est en lecture seule.
- L'admin peut supprimer définitivement une enquête terminée, sans synchro en attente ou en cours, en retapant son nom exact (`GET` puis `POST /admin/enquetes/{id}/suppression` ; le `GET` ne donne que le nombre de fiches et de membres). La ligne de l'enquête est verrouillée avant la vérification, et tout part en une transaction. Les comptes restent. L'historique garde qui, quand et le nom. **Une nouvelle table liée à une enquête s'ajoute à `supprimer_enquete`** (`services/enquetes.py`).

### Participation à plusieurs enquêtes
- Chaque niveau a une option `multi_enquetes`, y compris celui des enquêteurs. Le responsable principal décide.
- `multi_enquetes` est désactivé par défaut.
- Une personne ne peut être dans plusieurs enquêtes non terminées que si l'option est activée pour son niveau dans chacune d'elles.
- Les enquêtes terminées ne comptent pas dans cette vérification.

### Visibilité
- Un membre voit ses données et celles des membres placés sous lui, directement ou non, dans la même enquête.
- Le chef d'un membre appartient à la même enquête et a une position plus haute.
- Pour les soumissions, les membres retirés placés sous un membre restent comptés. Les soumissions sans membre ne sont visibles que par le niveau 1. L'admin voit l'état des synchros, jamais les soumissions.
- **Exception voulue** : avec `gerer_membres`, on voit les codes agent reçus que personne ne détient et leur nombre de fiches, pour pouvoir les attribuer, même si ces fiches sans membre ne sont visibles que par le niveau 1.

## 5. Base de données

Les colonnes ci-dessous sont l'essentiel, pas la liste complète.

| Table | Colonnes principales |
|---|---|
| `users` | username, password_hash, est_admin, est_actif |
| `enquetes` | nom, statut (preparation, active, terminee), fuseau_horaire, type_source, config_source (JSONB), secret_source (chiffré), synchro_intervalle_minutes |
| `niveaux` | enquete_id, position, nom, droits, multi_enquetes |
| `membres` | user_id, enquete_id, niveau_id, chef_id (vers membres), code_agent, retire_le |
| `variables` | enquete_id, nom_source, libelle, type, fonction (date, debut, fin, latitude, longitude, agent, statut ou vide), format_date, valeurs_statut, absente_de_la_source, repetee, rang_fiche, ordre |
| `modalites` | variable_id, valeur, libelle, ordre |
| `soumissions` | enquete_id, id_source, membre_id, code_agent, statut, debut, fin, date_entretien, latitude, longitude, reponses (JSONB), partielle, supprimee_le, validite (valide, invalide, a_evaluer ou vide), reponses_changees_depuis_rejet |
| `regles` | enquete_id, type, active, parametres |
| `controles` | soumission_id, type_regle, resultat, valeur |
| `evaluations` | soumission_id, membre_id (qui décide), decision (validee, rejetee), motif, decide_le, problemes (acceptés), reponses_empreinte |
| `zones` | enquete_id, nom, latitude, longitude, rayon_metres |
| `affectations` | enquete_id, zone_id, membre_id, date_debut, date_fin, est_active |
| `quotas` | enquete_id, description, definition (JSONB), est_actif, createur_id (vers membres) |
| `objectifs_quota` | enquete_id, quota_id, membre_id, cible |
| `messages` | enquete_id, expediteur_id (vers membres), cible (tous, niveau ou membre), cible_id, cible_nom, titre, contenu, envoye_le |
| `messages_destinataires` | message_id, membre_id, enquete_id |
| `exports` | enquete_id, membre_id, fait_le, filtres (JSONB), fiches |
| `trace_admin` | fait_le, acteur_id (vers users), acteur, action, compte, enquete, detail |
| `essais_connexion` | cle (empreinte), echecs, dernier_le, attendre_jusqu_a |
| `synchros` | enquete_id, origine, etat (en_attente, en_cours, reussie, echec), demandee_le, debut, fin, lues, ajoutees, modifiees, supprimees, statuts_non_declares, codes_inconnus, dates_illisibles, gps_illisibles, caracteres_nuls, illisibles, fiches_illisibles, erreur, suppressions_acceptees, suppressions_refusees |

### Contraintes
- `membres` : (user_id, enquete_id) unique.
- `membres` : un compte avec `est_admin` à vrai est refusé.
- `membres` : (enquete_id, code_agent) unique. Une personne peut donc avoir un code différent dans chaque enquête.
- `niveaux` : (enquete_id, position) unique.
- `membres` : un seul membre de niveau 1 non retiré par enquête.
- `soumissions` : (enquete_id, id_source) unique.
- `variables` : (enquete_id, nom_source) unique. Une fonction n'est portée que par une variable.
- `synchros` : une seule en attente ou en cours par enquête.
- `regles` : (enquete_id, type) unique. `controles` : (soumission_id, type_regle) unique.
- `affectations` : la zone et le membre appartiennent à la même enquête.
- `objectifs_quota` : (quota_id, membre_id) unique ; le quota et le membre appartiennent à la même enquête.
- Les dates avec heure sont stockées avec fuseau (`timestamptz`). Les règles de jour et d'heure utilisent le fuseau de l'enquête.

### Principes
- Pas de table par questionnaire : les réponses vont dans `reponses` (JSONB).
- Pas de compteur de quota stocké : on compte les soumissions `valide` quand on en a besoin.
- Une soumission disparue de la source est marquée avec `supprimee_le`, jamais effacée.
- Une soumission dont le code agent est inconnu est gardée et signalée, avec `membre_id` vide.

## 6. Connecteurs

Tous les connecteurs offrent les mêmes fonctions :

- `tester_connexion()` : dit si la source répond.
- `lister_variables()` : renvoie les variables du questionnaire.
- `lire_soumissions()` : renvoie toutes les soumissions, brutes, par lots et dans un ordre fixe.

`reponses` ne contient que les réponses aux variables du questionnaire, sans horloge, version ni autre champ technique de la source : sinon la règle doublon ne reconnaît plus deux questionnaires identiques. Un connecteur signale à part un questionnaire non terminé (`partielle`), et un questionnaire qu'il ne sait pas lire (`illisible` : la raison, sans aucune réponse, et sans réponses). Il ne fait pas échouer la lecture pour un seul questionnaire.

Chaque variable a un type parmi `texte`, `nombre`, `liste`, `choix_multiple` (la réponse est une liste de codes), `date` et `heure` : les connecteurs n'en utilisent pas d'autres. Ils signalent aussi les variables répétées dans un même questionnaire (`repetee`). Les variables `date` et `heure` peuvent avoir un format, comme celles qui ont une fonction date, début ou fin.

La conversion en colonnes fixes (date, GPS, agent...) se fait ensuite dans une étape commune, grâce à la `fonction` donnée à chaque variable. Une variable répétée ne peut pas recevoir de fonction ; si elle le devient après le réglage, la conversion la traite comme absente.

### Réglage de la source
- Seul l'admin règle la source : `config_source` (non secret) et `secret_source`, chiffré avec `SOURCE_SECRET_KEY`, différente de `SECRET_KEY` et obligatoire.
- Changer `config_source` oblige à ressaisir le secret, pour ne pas envoyer un ancien mot de passe à une nouvelle adresse.
- Le secret n'est jamais renvoyé par l'API, ni écrit dans un journal ou un message d'erreur.
- L'admin peut tester la connexion. L'admin et les membres ayant `gerer_regles` peuvent importer les variables sans synchro, aussi en préparation, sans voir la source ni son secret.
- Une variable disparue de la source est signalée, jamais effacée. L'import garde les réglages déjà faits.

### Conversion
- Une valeur illisible devient vide, sans être devinée. La réponse brute est conservée.
- Le format d'une variable début ou fin peut être `unix` (secondes depuis 1970, UTC). Il n'est jamais deviné : le responsable le choisit.
- Le format d'une heure (début, fin ou variable de type `heure`) peut être `HHMM` ou `HHMMSS` : des chiffres auxquels on rend leurs zéros de tête (`30` donne 00:30 en `HHMM`).
- Si aucune variable n'a la fonction date, la date d'entretien est le jour du début, dans le fuseau de l'enquête.
- Dates sans format précisé : `AAAA-MM-JJ`, `AAAAMMJJ` ou date et heure ISO, avec ou sans fuseau. Sans fuseau, c'est celui de l'enquête.
- Heures : `1430` donne 14:30, `930` donne 09:30. Une heure seule sans date d'entretien reste vide. Une fin antérieure au début n'est pas corrigée.
- GPS : 0,0 compte comme absent.
- Statut : le responsable indique les valeurs qui veulent dire complet, partiel ou refus. Une valeur non déclarée donne un statut vide. Sans variable de statut, tout est complet. Un questionnaire que la source dit non terminé est partiel sans aucun réglage, sauf si un refus est déclaré.
- Changer une fonction, un format ou le fuseau de l'enquête reconvertit les soumissions et relance les contrôles, sans retélécharger.

### Connecteur CSPro
- Il se relie directement au serveur CSWeb. La base MySQL intermédiaire disparaît.
- Réglages d'une enquête : `adresse` du serveur et `dictionnaire` dans la configuration ; `username` et `password` d'un compte CSWeb dans le secret. Ce compte doit pouvoir lire les dictionnaires et les données du dictionnaire, rien de plus.
- HTTPS obligatoire (HTTP seulement vers la machine locale, avec `CSWEB_HTTP_LOCAL=1`, pour les tests). Aucune redirection n'est suivie. Délais de 10 s pour se connecter et 60 s pour lire, 3 essais sur panne passagère, jeton renouvelé une fois.
- Les fiches sont lues avec l'en-tête `x-csw-cases-options`, qui n'écrit rien dans CSWeb mais **n'est pas documenté** : un seul endroit du code l'utilise et vérifie la forme de chaque réponse. La lecture officielle (synchronisation) écrit dans l'historique de CSWeb.
- Lecture par position croissante, 1 000 fiches par page. À la fin, on demande le nombre de fiches non supprimées jusqu'à la dernière position lue : échec seulement si on en a lu moins. Celles arrivées après viendront à la synchro suivante.
- L'identifiant d'une soumission est l'`uuid` de la fiche. Une fiche supprimée n'est pas lue. Une fiche avec `partialSave` est partielle.
- Dictionnaire de CSPro 8 seulement (JSON). Un dictionnaire plus ancien est refusé : il faut le republier avec CSPro 8.
- Types : `nombre`, `texte`, `liste` (liste de valeurs sans intervalle) et `choix_multiple` (case à cocher, déclarée dans le dictionnaire ou par la règle par défaut de CSPro). Les dates et heures restent des nombres ou des textes : le responsable choisit leur format.
- Un nombre entier dont le dictionnaire dit `zeroFill` est rendu en texte, complété à sa longueur (`007`, `0030`), comme ses modalités. Un code agent, ou une valeur de statut, se saisit donc avec ses zéros. Les quotas le comparent toujours comme un nombre. Un nombre à virgule n'est pas complété.
- Est répétée toute variable d'un enregistrement ou d'un item à plusieurs occurrences, ou d'un niveau 2 ou 3. Sa réponse est une liste, avec un vide pour chaque occurrence sans réponse.
- Les photos, sons, documents et tracés ne sont ni des variables ni des réponses.
- Une fiche qui n'a pas la forme prévue par le dictionnaire est signalée illisible (section 7), avec la variable en cause. Une variable retirée du dictionnaire est ignorée.
- La lecture échoue en entier seulement si CSWeb lui-même répond autrement que prévu : forme d'une page ou d'un comptage, fiche supprimée malgré le filtre, fiche sans identifiant.

### Ordre et méthode
CSPro d'abord, Kobo ensuite. Vérifier l'API de chaque outil dans sa documentation officielle avant de coder, sans deviner les adresses ni les champs.

## 7. Synchronisation

1. Ouvrir une ligne dans `synchros` et empêcher deux synchros en même temps pour la même enquête.
2. Lire toute la source avec le connecteur.
3. Convertir les données.
4. Dans une seule transaction : ajouter, modifier, marquer les suppressions, calculer les contrôles.
5. Fermer la ligne `synchros` avec le bon état.

Si la lecture est interrompue, rien n'est modifié et l'état est `echec`. On ne marque des suppressions que si la source a été lue en entier.
La synchro se lance par un bouton et de façon planifiée.

- Le bouton et la planification créent une demande dans `synchros`. Seules les enquêtes actives sont synchronisées.
- L'intervalle est réglé par enquête avec `gerer_regles` : 15 minutes au minimum, désactivé par défaut.
- Un processus séparé de l'API (`python -m app.worker`) traite les demandes. Un verrou PostgreSQL garantit qu'un seul tourne. Après une erreur imprévue ou un redémarrage, une synchro interrompue passe en `echec` au tour suivant.
- Une source qui ne renvoie rien alors que l'enquête a des soumissions est un échec.
- Une soumission renvoyée deux fois à l'identique est gardée une fois. Avec un contenu différent, c'est un échec : le message donne l'identifiant, jamais les réponses. Une soumission sans identifiant est aussi un échec.
- Une soumission qui réapparaît n'est plus marquée supprimée.
- Si une synchro doit marquer supprimées au moins 10 soumissions et plus de 10 % des soumissions présentes, c'est un échec et rien ne change. Le message donne les nombres. Avec `gerer_regles`, on peut relancer en acceptant ce nombre de suppressions, pour cette synchro seulement. Une synchro planifiée n'accepte jamais.
- Un questionnaire illisible ne bloque pas la synchro : l'ancienne version est gardée telle quelle et n'est pas marquée supprimée (si elle l'était, elle ne l'est plus), et rien n'est créé s'il n'y en avait pas. La synchro donne leur nombre, et les 20 premiers identifiants avec leur raison. S'il y en a au moins 10 et plus de 10 % des questionnaires lus, c'est un échec et rien ne change.
- PostgreSQL refuse le caractère nul (U+0000) et les demi-caractères Unicode isolés : ils sont retirés à la lecture, et la synchro compte les soumissions concernées.
- La synchro compte les lignes à statut non déclaré, à code agent inconnu, à date ou GPS illisible.

### Avis de synchro
Deux avis, sans e-mail, sur Suivi avec `gerer_regles` (`GET /{enquete_id}/synchros/avis`) et dans la liste des enquêtes de l'admin :
- **échec** : la dernière synchro finie a échoué, même récente, quel que soit le statut de l'enquête ;
- **retard** : enquête active et planifiée, sans synchro finie depuis plus de deux intervalles (comptés depuis la première demande s'il n'y en a aucune de finie). Sans aucune demande, « Aucune synchro pour le moment » s'affiche tout de suite : le processus crée les demandes, il n'a peut-être jamais démarré.

## 8. Contrôles qualité

Une petite fonction par règle. Une règle par type et par enquête, inactive par défaut, réglée avec `gerer_regles`.

- Résultats possibles d'une règle : `reussi`, `echoue`, `a_evaluer`.
- `a_evaluer` : la donnée nécessaire est absente ou illisible (ex. pas de GPS). Un supérieur doit trancher à la main.
- Une soumission partielle n'est pas une soumission suspecte : les deux sont comptées à part.
- Les contrôles sont recalculés dans la transaction de la synchro, et à chaque changement d'une règle, d'une variable, d'une zone, d'une affectation, d'un code agent, d'un chef ou du fuseau. Ajouter ou modifier un membre ne recalcule que si une soumission change de membre, ou si un chef change alors que l'enquête a des affectations actives.

### Les règles
Toutes les heures et tous les jours sont ceux du fuseau de l'enquête. Le jour d'une soumission est sa date d'entretien, sinon le jour de son début.

| Règle | Réussie si | `a_evaluer` si |
|---|---|---|
| `duree_minimale` (minutes) | durée au moins égale au minimum | début ou fin absent, ou fin avant début |
| `heures_travail` (début, fin) | début et fin le même jour et dans la plage, bornes comprises, à la minute. La plage ne passe pas minuit | début ou fin absent, ou fin avant début |
| `jours_interdits` (jours de la semaine, dates) | le jour n'est pas interdit | pas de jour, ou fin avant début |
| `gps` | dans le rayon d'au moins une zone, distance au mètre, rayon compris | pas de GPS, pas de membre, pas de jour ou pas de zone |
| `max_par_jour` (maximum) | dans les premières de la journée de l'agent | en trop, ou agent ou jour inconnu |
| `doublon` | première reçue parmi les soumissions aux mêmes réponses | copie d'une soumission reçue avant |

- Doublon : sur les soumissions complètes et non supprimées d'une même enquête, aux réponses exactement identiques, hormis les variables que la règle demande d'ignorer (`variables_ignorees`, facultatif : identifiant ou heure technique). L'ordre est celui de réception. La copie porte l'identifiant de la première, même si celle-ci a été rejetée à la main. Cet identifiant n'est montré qu'à une personne qui a accès à la première ; les autres voient seulement qu'il y a un doublon.
- Zones utilisées : celles du membre, sinon celles de son chef le plus proche qui en a, actives à la date de l'entretien.
- Affectation : `est_active` à faux l'annule pour toutes les dates. Pour la terminer sans toucher au passé, on met une `date_fin`.
- Maximum par jour : par membre, sinon par code agent, sur les soumissions complètes et non supprimées. L'ordre est l'heure de début, puis `id_source`. Les soumissions en trop sont `a_evaluer`, jamais `echoue`. S'il y a dépassement, une soumission sans heure de début est `a_evaluer` et ne prend pas de rang. Une soumission décidée à la main garde son rang.

### Validité d'une soumission
Seules les soumissions complètes et non supprimées ont une validité.

| Résultat des règles actives | Validité |
|---|---|
| Toutes réussies, ou aucune règle active | `valide` |
| Au moins une échouée | `invalide` |
| Aucune échouée, au moins une à évaluer | `a_evaluer` |

### Évaluation manuelle
- Valider une soumission `a_evaluer` demande `evaluer_soumissions` ; une soumission `invalide`, `valider_invalides`.
- Rejeter une soumission `a_evaluer` ou `invalide` demande `evaluer_soumissions` ; une soumission dont tous les contrôles sont bons, `rejeter_valides`.
- Seulement pour les membres placés sous soi, jamais pour ses propres soumissions. Une soumission sans membre : le niveau 1 seulement.
- L'API renvoie avec chaque soumission une `version`, qui résume ses réponses, les résultats de ses contrôles et sa dernière décision. La demande de décision la renvoie ; si elle a changé, la décision est refusée (409).
- Un motif est obligatoire pour rejeter, pour valider une soumission `invalide` et pour remplacer une décision.
- Une décision ne peut être remplacée que par son auteur ou par un membre placé au-dessus de lui, avec le droit nécessaire. Exception : une validation dont les réponses ont changé depuis ne bloque plus personne ; toute personne ayant le droit peut décider à nouveau. Les rejets ne font pas exception. Rétablir une soumission rejetée dont les contrôles sont bons demande `evaluer_soumissions` ou `rejeter_valides`.
- On garde qui a décidé, quand et pourquoi. L'historique n'est jamais effacé. Seule la dernière décision compte.
- **Validation** : elle s'applique tant que les réponses sont les mêmes qu'au moment de la décision et que chaque problème actuel (règle et résultat) faisait partie de ceux acceptés. Elle n'est pas perdue : si la cause disparaît, elle s'applique à nouveau, tant qu'aucune décision ne l'a remplacée.
- **Rejet** : définitif pour la machine. Ni une synchro, ni un recalcul, ni un changement de règle ne rend la soumission valide. Les contrôles restent calculés pour information. Si les réponses ont changé depuis, un indicateur le signale.
- Une soumission `a_evaluer` ne compte pas dans les quotas tant qu'elle n'est pas validée.
- Le tableau de bord affiche le nombre de soumissions à évaluer, avec une liste pour les traiter.

## 9. API et interface

- Les routes d'une enquête commencent par `/api/v1/enquetes/{enquete_id}/`.
- Les routes d'administration commencent par `/api/v1/admin/` et sont réservées aux comptes admin.
- Un compte admin est refusé sur les routes de données d'une enquête.
- Sur les routes d'une enquête, le serveur vérifie à chaque requête que l'utilisateur est membre de cette enquête et qu'il a le droit demandé.
- Le portail admin est séparé de l'interface des enquêtes : pages et menu différents.
- Après connexion, un compte admin arrive sur le portail admin, les autres sur leur enquête.
- L'interface des enquêtes a un sélecteur d'enquête, visible seulement si la personne en suit plusieurs.
- Une page n'affiche jamais les données de deux enquêtes à la fois.

### Mise en ligne
- En production, le cookie de session exige HTTPS : sur une adresse `http://`, la connexion ne tient pas. Cette exigence est voulue.
- Seule l'interface est publique, derrière nginx ; `docker-compose.yml` ne publie l'API et l'interface que sur `127.0.0.1`.
- L'interface construite (réglage `standalone`) se lance par `npm start`, qui démarre son propre serveur. Voir `DEPLOYMENT.md`.

### Surveillance
`GET /api/v1/sante`, publique, et `/sante` sur l'interface, sans connexion : 200 si l'API, la base et le processus de synchro répondent, sinon 503, sans corps. Le processus est présent si son verrou est dans `pg_locks` ; il n'est pas compté avec `DEMO=1`. Réponse en 3 secondes environ, base bloquée comprise. Rien n'est écrit.

### Sauvegarde
`scripts/sauvegarde.sh` et `scripts/restauration.sh` (vers une base nouvelle seulement). Voir `DEPLOYMENT.md`.

### Portail de démonstration
- Mode `DEMO=1`, éteint par défaut, sur une installation à part (`docker-compose.demo.yml`, sans worker). L'API refuse alors de démarrer si le nom de sa base ne finit pas par `_demo`.
- `GET /api/v1/auth/demo`, publique, dit si le mode est actif. `POST /api/v1/auth/demo` ouvre une session pour un rôle d'une liste fixe (`directeur`, `superviseur`, `controleur`, `agent`), jamais admin ; 404 hors démonstration.
- Un seul endroit (`core/demo.py`), avant toute route, refuse ce qui n'est pas `GET`, `HEAD` ou `OPTIONS`, la connexion par mot de passe comprise, ainsi que l'export Excel, qui écrit une trace : 403, « Démonstration : rien n'est enregistré. » **Une route `GET` ne doit donc jamais écrire dans la base**, sinon l'ajouter à ce blocage.
- Les boutons de modification restent visibles selon les droits du rôle ; un appui affiche ce message sur la page.
- La page de connexion propose les quatre rôles à la place du formulaire, et un bandeau est sur toutes les pages. Hors démonstration, rien n'en parle.
- `python -m app.demo --recommencer` vide la base et la remplit (`DEMO=1` et nom en `_demo` exigés). Les sessions ouvertes sont fermées. Après un échec, la relancer suffit.
- Les fiches vont jusqu'au jour même, sauf le dimanche, et celles du dernier jour sont toutes entre 8 h et 11 h. Une fiche de Codjo, ce jour-là, dure 3 minutes à 400 m de sa zone : elle reste invalide et sans décision.

### Base de l'interface
- Style « carnet de terrain » : `docs/maquettes/STYLE.md`. Les polices sont servies par l'application.
- Le navigateur n'appelle jamais l'API : seul le serveur Next le fait, avec le jeton gardé dans un cookie `httpOnly`.
- Trois tailles : sous 700 px un menu latéral, jusqu'à 1099 px des onglets sous la barre, au-delà des onglets dans la barre.
- Un onglet s'affiche selon les droits renvoyés par le serveur, jamais selon le nom d'un niveau : Suivi, Fiches, Carte, Quotas et Messages pour tous ; À évaluer avec `evaluer_soumissions` ; Équipe avec `gerer_membres` ; Réglages avec `gerer_regles` ou `gerer_zones`, et toujours pour le niveau 1. Dans Réglages : contrôles, variables et synchro (`gerer_regles`), zones (`gerer_zones`), niveaux (niveau 1). Dans Messages, le bouton Écrire demande `envoyer_messages`.
- Cela ne protège rien : le serveur seul autorise. Ouvrir une adresse interdite affiche un refus, sans données.
- Le sélecteur d'enquête n'apparaît qu'avec plusieurs enquêtes.
- `GET /api/v1/auth/moi` dit qui est connecté (identifiant, admin ou non).

### Connexion et session
- Après connexion, un admin va au portail, les autres à leur enquête : la dernière choisie par ce compte s'il en est toujours membre, sinon la première non terminée. Sans enquête, une page l'explique.
- L'adresse demandée avant la connexion est reprise seulement si elle reste dans l'application (un chemin, jamais une autre origine).
- Une session refusée par l'API (jeton périmé, mot de passe changé, compte désactivé) ramène à la connexion avec un message, et le cookie est effacé (`/deconnexion`, sans effet sur une session encore valable).

### Portail admin
- Pages Enquêtes et Comptes, chacune avec une liste et le détail de la ligne choisie, et Historique (50 lignes par page). Créer un administrateur demande une confirmation.
- L'admin peut placer un compte dans une enquête, à sa création (`ajout` dans `POST /admin/comptes`) ou après (`POST /admin/comptes/{id}/enquetes`) : enquête, niveau (jamais le 1), chef et code agent facultatif. Le compte et l'ajout réussissent ensemble ou pas du tout, avec les règles d'un ajout ordinaire. Une enquête terminée ou sans responsable principal le refuse.
- L'admin ne donne pas un code détenu par quelqu'un d'autre ni un code qui a des fiches, et le refus est le même dans les deux cas. Pour choisir le chef, `GET /admin/enquetes/{id}/membres` ne donne que l'identifiant et le niveau des membres actifs.
- `/admin` renvoie vers `/admin/enquetes`.
- Une confirmation est demandée avant de terminer une enquête, désactiver un compte ou remplacer un responsable principal.
- Les cases d'un niveau s'enregistrent à chaque appui. Le droit `exporter_fiches` est visible mais ne se change pas au portail (il se coche dans Réglages, par le responsable principal). Une enquête terminée se lit seulement et peut être rouverte.
- Le secret d'une source n'est jamais réaffiché : des champs vides le conservent.
- La liste des comptes (`GET /api/v1/admin/comptes`) donne le nom des enquêtes de chacun (membres non retirés), et rien de leur contenu.
- Une enquête non terminée se renomme au portail.
- La fenêtre « Régler la source CSPro » explique chaque champ avec un exemple fictif et renvoie vers la personne qui gère CSWeb.
- Pas encore dans l'interface : le réglage d'une source Kobo, le changement du fuseau d'une enquête.

### Fiche d'une soumission
- Avec `gerer_regles`, on choisit une liste ordonnée de variables importantes, affichées en premier sur une fiche (`GET` et `PUT /{enquete_id}/variables-importantes`, le `PUT` remplace la liste). Elle est vide par défaut : aucune réponse n'est alors affichée d'office, et rien n'est choisi à la place du responsable.
- Une variable absente de la source reste dans la liste, sans être affichée. Une enquête terminée ne permet plus de changer la liste.
- Ce choix ne change ni les contrôles, ni la validité, ni la version d'une fiche.
- Le détail d'une soumission, et lui seul, donne à toute personne qui peut la lire : `importantes` (les variables choisies, dans l'ordre choisi, avec une valeur vide si la question est sans réponse) puis `fiche` (les questions répondues, dans l'ordre du questionnaire). La route des variables reste réservée à `gerer_regles`.
- Chaque entrée donne le nom, le libellé, le type, `repetee`, `disparue`, la valeur brute et `modalite`, qui a la forme de la valeur (liste pour un choix multiple ou une variable répétée, liste de listes pour les deux), vide où aucun libellé n'existe. La modalité est cherchée par texte exact, puis comme nombre (`1` = `01`).
- Une variable disparue de la source n'est pas dans `importantes`. Ses anciennes réponses sont à la fin de `fiche`, marquées `disparue`.
- L'ordre du questionnaire est celui du dernier import.

### Listes des fiches
- Filtres de la liste, des fiches à évaluer et des nombres par état : `membre_id` (la personne seule, ou avec celles placées sous elle si `avec_equipe`), `du` et `au` (bornes comprises, sur le jour d'entretien sinon le jour du début, dans le fuseau de l'enquête ; une fiche sans jour est alors exclue). Un membre qu'on ne peut pas voir donne 404. `sans_membre` ne garde que les fiches sans membre (le niveau 1 seul en voit).
- Chaque fiche porte `agent` (l'identifiant du compte, vide sans membre) et `zones` : celles qui s'appliquent à l'agent ce jour-là, comme pour le contrôle GPS (les siennes, sinon celles de son chef le plus proche qui en a). Vide sans membre ou sans jour.
- Les listes ne renvoient pas `reponses` : seul le détail les donne.
- La liste filtre aussi par `etat` (comme la carte) et commence par les plus récentes avec `recentes`.
- `GET /{enquete_id}/soumissions/agents` donne les personnes du filtre par agent : les membres visibles actifs, et ceux retirés qui ont des fiches.
- Page Fiches : les filtres sont dans l'adresse de la page. Le détail montre les problèmes, les réponses importantes, toutes les réponses à la demande avec une recherche, et l'historique des décisions. Avec `exporter_fiches`, « Exporter vers Excel » reprend les filtres affichés : le serveur Next relaie le fichier au fur et à mesure (`/enquetes/{id}/fiches/export`), sans le garder en mémoire, et le jeton ne quitte pas les serveurs.

### Problèmes en français
- Avec `voir_details_controles`, chaque fiche porte `problemes` : un titre et une précision en français simple (« Durée trop courte », « 6 minutes, minimum 15. »), composés par le serveur. **Le nom technique d'une règle n'est jamais affiché**, ni dans l'interface ni dans l'export. Sans ce droit, `problemes` est vide.
- Le détail porte aussi `position` : la distance de la fiche au bord de la zone du jour la plus proche (« À 5,2 km de la zone X. », « Dans la zone X. », « Aucune position reçue. »), même si la règle GPS est inactive.
- Chaque décision de l'historique porte `libelles`, les noms des problèmes acceptés.

### Page Suivi
La semaine en cours (fuseau de l'enquête) et les précédentes, jamais les suivantes. Le dimanche n'est affiché que s'il a des fiches. Une case montre les fiches à évaluer de l'agent ce jour-là. Avec `gerer_regles`, la dernière synchro et ses fiches illisibles.

### Décisions dans l'interface
- Le détail donne `actions` : les décisions permises à la personne sur cette fiche, et `motif_obligatoire`. Elles viennent des mêmes règles que l'enregistrement, mais ne sont qu'une aide à l'affichage : le serveur revérifie tout. Aucune sur une enquête terminée ; une décision qui s'applique déjà n'est pas reproposée.
- Les mêmes boutons sont sur la page À évaluer et dans le détail d'une fiche. Après une décision, À évaluer passe à la suivante. Un refus 409 recharge la fiche ; sans réponse du serveur : « Décision non enregistrée, réessayez. » Un double appui n'envoie qu'une décision.

### Agents par jour
`GET /{enquete_id}/soumissions/agents-par-jour?du=&au=`, 31 jours au maximum : par membre et par jour (tous les jours de la période, zéros compris), le nombre de fiches non supprimées, quel que soit leur statut, et le nombre à évaluer, avec les totaux par membre, par jour et général.
- Sont listés les membres visibles dont le niveau a `collecter`, et tout membre visible, même retiré, qui a des fiches sur la période. Le niveau 1, qui a tous les droits, n'apparaît que s'il a des fiches. Chacun compte ses propres fiches, pas celles de son équipe.
- Les totaux sont ceux des membres. Les fiches sans membre (niveau 1 seulement) et les fiches sans jour (toutes périodes) sont données à part.

### Points de la carte
`GET /{enquete_id}/soumissions/points`, avec les filtres des listes et `etat` (`valide`, `invalide`, `a_evaluer`, `partiel`, `refus` ou `statut_vide`) : pour chaque fiche non supprimée, identifiant, position, état, membre et agent, sans aucune réponse. Les fiches sans position sont dans une seconde liste, sans position. Chaque liste a 5 000 lignes au maximum, avec son indicateur de coupure (`coupe`, `sans_position_coupe`).

Sur téléphone, les filtres de Fiches et de Carte sont repliés derrière un bouton « Filtres » qui dit combien sont actifs.

### Page Carte
- Leaflet et le fond OpenStreetMap, avec la mention obligatoire. Le navigateur charge les images du fond directement chez OpenStreetMap, qui voit donc la région regardée, jamais les fiches. Sans le fond, la page marche.
- Mêmes filtres que la liste des fiches, avec l'état. Les points sont regroupés quand ils se serrent ; les fiches sans position sont à part ; une liste coupée est annoncée.
- `GET /{enquete_id}/zones-carte?du=&au=` ne demande pas `gerer_zones` : le niveau 1 reçoit toutes les zones, les autres celles qui s'appliquent à eux et aux personnes placées sous eux, héritées d'un chef comprises, un jour au moins de la période.

### Page Équipe
- `GET /{enquete_id}/equipe` (`gerer_membres`) : soi-même et les personnes placées sous soi, avec niveau, chef (s'il est visible), code, zones du jour (héritées comprises) et nombre de ses propres fiches non supprimées.
- On ajoute en tapant l'identifiant d'un compte : aucune liste des comptes n'est montrée. Un identifiant inconnu le dit (« Demandez à l'administrateur de le créer. ») ; un compte admin ou désactivé est refusé sans dire pourquoi.
- Le code se choisit parmi les codes reçus libres ou se saisit ; la page dit s'il est réservé ou s'il a déjà des fiches.
- Les zones d'une personne s'affectent ici avec `gerer_zones`, et depuis Réglages (pour qui n'a pas `gerer_membres`).
- `GET /{enquete_id}/fiches-concernees` (`gerer_membres`, `gerer_zones` ou `gerer_regles`) : le nombre de fiches de toute l'enquête, pour prévenir avant un changement qui recalcule les contrôles. Seul ce nombre est donné.

### Page Réglages
- Parties : Contrôles, Variables et Synchro (`gerer_regles`), Zones (`gerer_zones`), Niveaux et Exports (niveau 1). Une enquête terminée se lit, sans bouton de modification.
- Avant un changement qui recalcule toutes les fiches (règle, fonction, format ou statuts d'une variable, zone utilisée, affectation), une confirmation donne le nombre de fiches et rappelle que les rejets faits à la main restent.
- Un changement non enregistré est signalé et demandé avant de quitter la page (lien, déconnexion, changement d'enquête, fermeture ou rechargement). Le bouton « Précédent » du navigateur n'est pas retenu.
- `GET /{enquete_id}/zones` dit pour chaque zone si on peut la modifier (`modifiable`) et si elle a des affectations (`utilisee`). Une zone se place en touchant la carte ou par latitude et longitude.
- Chaque trace d'export porte `filtres_texte`, les filtres en français.

### Valeurs reçues
Pour saisir un code ou une valeur de statut sans erreur (zéros en tête compris), sur les fiches non supprimées, les plus fréquentes d'abord, 500 au maximum, avec `coupee` s'il y en a d'autres. `variable` est vide si aucune variable n'a la fonction.
- `GET /{enquete_id}/valeurs-recues/agent` (`gerer_membres`) : les codes libres, ceux du membre connecté et ceux des personnes placées sous lui, membres retirés compris ; tous pour le niveau 1. Pour chacun : le nombre de fiches et `libre`. Un code détenu par quelqu'un d'autre n'apparaît pas. Un code gardé par un membre retiré n'est pas libre.
- `GET /{enquete_id}/valeurs-recues/statut` (`gerer_regles`) : toute l'enquête, valeurs et nombres seulement.

### Messages
- `POST /{enquete_id}/messages` demande `envoyer_messages`. Cible : `tous` (les personnes placées sous soi), `niveau` (celles de ce niveau placées sous soi, le niveau devant être plus bas) ou `membre` (une personne placée sous soi). Le niveau 1 peut écrire à tout le monde. On ne s'écrit pas à soi-même.
- Les destinataires sont les membres actifs au moment de l'envoi, figés : une personne arrivée ou déplacée ensuite ne voit pas les anciens messages. S'il n'y en a aucun, l'envoi est refusé. Rien ne s'envoie dans une enquête terminée.
- `GET /{enquete_id}/messages` : les messages reçus et envoyés, les plus récents d'abord, paginés, avec expéditeur, cible (et son nom à l'envoi) et date. Pas de réponse ni de suppression.
- Texte brut : titre de 200 caractères au maximum, contenu de 2 000. L'interface doit l'afficher sans l'interpréter.
- Un membre retiré n'a plus accès à ses messages ; s'il revient, il les retrouve.

- Page Messages : reçus et envoyés, 20 par page, et « Écrire un message » (à toute son équipe, à un niveau plus bas ou à une personne) avec `envoyer_messages`. Le texte est montré tel quel, sans HTML ni liens.

### Export Excel
`GET /{enquete_id}/soumissions/export.xlsx` (`exporter_fiches`), aussi sur une enquête terminée : une ligne par fiche visible et non supprimée, avec les filtres `membre_id`, `avec_equipe`, `du` et `au` des listes, et `etat` comme la carte.
- Chaque export laisse une trace : qui, quand, quels filtres et combien de fiches, jamais le contenu. Pas de fichier si la trace ne s'enregistre pas. `GET /{enquete_id}/exports` la donne au niveau 1 seulement, les plus récents d'abord.
- Colonnes : id, id_source, agent, code, zone, jour, début, fin, durée (en minutes), état, problèmes, décision, auteur, date, motif (la dernière décision), puis les variables importantes présentes dans la source, en libellé, sinon en valeur brute. Les états et décisions sont écrits en français. Plusieurs réponses sont séparées par `; ` (les choix d'une même occurrence par `, `). Dates et heures dans le fuseau de l'enquête.
- Sans `voir_details_controles`, les problèmes et les motifs sont vides.
- Tout est écrit comme du texte : ni formule, ni lien, ni nombre (`007` reste `007`). Un texte trop long pour une cellule est coupé et se termine par `[…coupé]`. Au-delà d'un million de fiches, l'export est refusé : filtrer la période.
- Les fiches sont lues par lots, d'une même vue de la base, et écrites au fil de l'eau (XlsxWriter) dans un dossier temporaire réservé à l'application, envoyé par morceaux puis supprimé, même en cas d'erreur ou de connexion coupée. L'envoi ne commence qu'une fois le fichier complet.

## 10. Étapes

1. **Préparation** : branche, identifiants retirés, clé secrète obligatoire, tests en place.
2. **Base** : enquêtes, niveaux, membres et droits.
3. **Données** : soumissions, variables, connecteur CSPro, synchronisation.
4. **Contrôles et quotas**.
5. **Interface** : portail admin, sélecteur, liste des soumissions à évaluer, niveaux, réglages d'enquête, bouton de synchro.
6. **Connecteur Kobo** : il doit se brancher sans modifier le coeur.
7. **Nettoyage** : ancien code, anciennes tables, documentation.

Chaque étape se termine par des tests qui passent et une relecture avant la suivante.

## 11. Données existantes

- La nouvelle base démarre vide : aucune donnée de l'ancienne application n'est reprise.
- L'ancienne application et ses tables sont supprimées. La migration qui les retire s'arrête, sans rien changer, si l'une d'elles a des lignes (sauf les réglages globaux, remplis d'office) ou si un compte a encore un `role`. Le retour en arrière les recrée vides.
- En revenant en arrière sur une migration qui supprime `est_actif`, le mot de passe des comptes inactifs est remplacé par une valeur inutilisable, pour qu'ils restent bloqués.
- Les tests n'utilisent jamais de vraies données d'enquête.

## 12. Quotas

Un quota est un objectif sur toute l'enquête (ex. « 200 femmes interrogées par Koffi »). Il n'y a pas d'objectif par jour ou par semaine. On compte des soumissions, pas des personnes dans un ménage.

### Condition
- Format de l'interface : des groupes `and` ou `or` de règles `field`, `operator`, `value`. `field` est le `nom_source` d'une variable de l'enquête.
- Opérateurs : `equals`, `not_equals`, `in_list`, `not_in_list`, `is_null`, `is_not_null` pour tous les types ; `greater_than`, `less_than`, `greater_equal`, `less_equal` pour `nombre`, `date` et `heure` ; `contains`, `begins_with`, `ends_with` pour `texte`.
- `in_list` et `not_in_list` acceptent une liste ou un texte `"1,2,3"`.
- `nombre` : 1, "1", "01" et 1.0 sont égaux. Les codes d'une `liste` et d'un `choix_multiple` se comparent aussi comme des nombres.
- `choix_multiple` : `equals` et `in_list` sont vrais si au moins un choix correspond ; `not_equals` et `not_in_list` si aucun ne correspond.
- `equals` et `in_list` sont exacts sur le texte (espaces autour ignorés) ; `contains`, `begins_with` et `ends_with` ignorent les majuscules.
- Réponse absente ou illisible : seul `is_null` est vrai.
- Les réponses `date` et `heure` sont lues avec le format de la variable ; les valeurs d'une condition s'écrivent `AAAA-MM-JJ` et `HH:MM`. Les heures se comparent à la minute.
- Refusés à l'enregistrement : variable inconnue, disparue ou répétée, opérateur inconnu ou impossible pour le type, valeur illisible, valeur hors des modalités (seulement si la source en a fourni), groupe vide, plus de 10 groupes imbriqués ou de 200 règles.
- Si une variable disparaît de la source ensuite, le quota est signalé et le comptage continue. Si elle devient répétée ou change de type, les règles devenues inapplicables sont fausses et le quota est signalé.

### Comptage
- Seulement les soumissions de validité `valide`, comptées à la demande, sans compteur stocké. Le nombre de soumissions `a_evaluer` qui compteraient est donné à part.
- L'objectif d'un membre cumule ses soumissions et celles de toutes les personnes placées sous lui, membres retirés compris. Tout membre peut avoir un objectif.
- L'objectif du responsable principal en place compte toute l'enquête, y compris les soumissions sans membre et celles d'un ancien responsable et de ses anciens subordonnés.
- Un dépassement est montré tel quel.

### Droits
- `gerer_quotas` crée un quota et fixe les objectifs des personnes placées sous soi ; le niveau 1 fixe ceux de tous, le sien compris.
- Un quota n'est modifié ou désactivé que par son créateur ou une personne placée au-dessus de lui, et seulement si tous ses objectifs concernent des personnes placées sous soi. Le niveau 1 le peut toujours. Il n'est jamais supprimé.
- Un membre retiré ne reçoit pas de nouvel objectif. Une cible à 0 est permise.
- Un objectif est supprimé par qui peut le fixer.
- Chacun voit les quotas, avec le comptage des soumissions qu'il peut voir, ses objectifs et ceux de ses équipes. L'admin ne voit rien.

### Affichage
- Chaque quota porte `condition`, la condition en français (« Sexe : Femme et Âge : 60 ou plus »), et `modifiable`, pour la personne connectée.
- `GET /{enquete_id}/quotas/variables` (`gerer_quotas`, sans `gerer_regles`) : les questions sur lesquelles écrire une condition (ni disparues ni répétées), avec type, opérateurs permis et réponses possibles.
- Page Quotas : l'avancement général est rapporté à son propre objectif s'il existe ; sinon on ne montre que les nombres de fiches valides et à évaluer, sans pourcentage. L'interface crée des conditions sur un seul groupe (« toutes » ou « au moins une ») ; les groupes imbriqués créés par l'API s'affichent.

### Soumissions par jour
Une route donne le nombre de soumissions par jour d'entretien (sinon jour du début) et par validité, sur ce que le membre peut voir. Celles sans date sont données à part. Le jour d'une décision ne compte jamais.
