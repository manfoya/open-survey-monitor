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

### Niveaux
- Chaque enquête définit ses propres niveaux : 2 à 5, avec des noms libres.
- La position 1 est le responsable principal. C'est lui qui définit les niveaux, ou l'admin depuis son portail.
- Un niveau peut être renommé à tout moment. Il ne peut pas être supprimé tant qu'il a des membres.
- **Le code ne teste jamais le nom d'un niveau.** Il utilise la position et les droits.

### Droits d'un niveau (liste fixe)
| Droit | Effet |
|---|---|
| `collecter` | Peut avoir un code agent, des soumissions et des objectifs de quota |
| `voir_details_controles` | Voit pourquoi une soumission a échoué |
| `evaluer_soumissions` | Valide ou rejette les soumissions « à évaluer » des membres placés sous lui |
| `valider_invalides` | Valide malgré tout une soumission `invalide` d'un membre placé sous lui, avec un motif |
| `gerer_membres` | Ajoute et modifie des membres |
| `gerer_quotas` | Crée les quotas et fixe les objectifs |
| `gerer_zones` | Crée les zones et les affecte |
| `gerer_regles` | Modifie les règles de contrôle et les variables |
| `envoyer_messages` | Envoie des messages dans l'enquête |

Le niveau 1 a tous les droits. Pour les autres niveaux, c'est le responsable principal ou l'admin qui coche les droits.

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

### Participation à plusieurs enquêtes
- Chaque niveau a une option `multi_enquetes`, y compris celui des enquêteurs. Le responsable principal décide.
- `multi_enquetes` est désactivé par défaut.
- Une personne ne peut être dans plusieurs enquêtes non terminées que si l'option est activée pour son niveau dans chacune d'elles.
- Les enquêtes terminées ne comptent pas dans cette vérification.

### Visibilité
- Un membre voit ses données et celles des membres placés sous lui, directement ou non, dans la même enquête.
- Le chef d'un membre appartient à la même enquête et a une position plus haute.
- Pour les soumissions, les membres retirés placés sous un membre restent comptés. Les soumissions sans membre ne sont visibles que par le niveau 1. L'admin voit l'état des synchros, jamais les soumissions.

## 5. Base de données

Les colonnes ci-dessous sont l'essentiel, pas la liste complète.

| Table | Colonnes principales |
|---|---|
| `users` | username, password_hash, est_admin, est_actif |
| `enquetes` | nom, statut (preparation, active, terminee), fuseau_horaire, type_source, config_source (JSONB), secret_source (chiffré), synchro_intervalle_minutes |
| `niveaux` | enquete_id, position, nom, droits, multi_enquetes |
| `membres` | user_id, enquete_id, niveau_id, chef_id (vers membres), code_agent, retire_le |
| `variables` | enquete_id, nom_source, libelle, type, fonction (date, debut, fin, latitude, longitude, agent, statut ou vide), format_date, valeurs_statut, absente_de_la_source |
| `modalites` | variable_id, valeur, libelle, ordre |
| `soumissions` | enquete_id, id_source, membre_id, code_agent, statut, debut, fin, date_entretien, latitude, longitude, reponses (JSONB), supprimee_le |
| `regles` | enquete_id, type, active, parametres |
| `controles` | soumission_id, type_regle, resultat, valeur |
| `evaluations` | soumission_id, membre_id (qui décide), decision (validee, rejetee), motif, decide_le |
| `zones` | enquete_id, nom, latitude, longitude, rayon_metres |
| `affectations` | zone_id, membre_id, date_debut, date_fin, est_active |
| `quotas` | enquete_id, description, definition, est_actif |
| `objectifs_quota` | quota_id, membre_id, cible |
| `messages` | enquete_id, expediteur, cible (tous, un niveau ou un membre), titre, contenu |
| `synchros` | enquete_id, origine, etat (en_attente, en_cours, reussie, echec), demandee_le, debut, fin, lues, ajoutees, modifiees, supprimees, statuts_non_declares, codes_inconnus, dates_illisibles, gps_illisibles, erreur |

### Contraintes
- `membres` : (user_id, enquete_id) unique.
- `membres` : un compte avec `est_admin` à vrai est refusé.
- `membres` : (enquete_id, code_agent) unique. Une personne peut donc avoir un code différent dans chaque enquête.
- `niveaux` : (enquete_id, position) unique.
- `membres` : un seul membre de niveau 1 non retiré par enquête.
- `soumissions` : (enquete_id, id_source) unique.
- `variables` : (enquete_id, nom_source) unique. Une fonction n'est portée que par une variable.
- `synchros` : une seule en attente ou en cours par enquête.
- Les tables `ancien_variables` et `ancien_modalites` servent à l'ancienne application jusqu'à l'étape 7.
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

La conversion en colonnes fixes (date, GPS, agent...) se fait ensuite dans une étape commune, grâce à la `fonction` donnée à chaque variable.

### Réglage de la source
- Seul l'admin règle la source : `config_source` (non secret) et `secret_source`, chiffré avec `SOURCE_SECRET_KEY`, différente de `SECRET_KEY` et obligatoire.
- Changer `config_source` oblige à ressaisir le secret, pour ne pas envoyer un ancien mot de passe à une nouvelle adresse.
- Le secret n'est jamais renvoyé par l'API, ni écrit dans un journal ou un message d'erreur.
- L'admin peut tester la connexion. L'admin et les membres ayant `gerer_regles` peuvent importer les variables sans synchro, aussi en préparation, sans voir la source ni son secret.
- Une variable disparue de la source est signalée, jamais effacée. L'import garde les réglages déjà faits.

### Conversion
- Une valeur illisible devient vide, sans être devinée. La réponse brute est conservée.
- Le format d'une variable début ou fin peut être `unix` (secondes depuis 1970, UTC). Il n'est jamais deviné : le responsable le choisit.
- Si aucune variable n'a la fonction date, la date d'entretien est le jour du début, dans le fuseau de l'enquête.
- Dates sans format précisé : `AAAA-MM-JJ`, `AAAAMMJJ` ou date et heure ISO, avec ou sans fuseau. Sans fuseau, c'est celui de l'enquête.
- Heures : `1430` donne 14:30, `930` donne 09:30. Une heure seule sans date d'entretien reste vide. Une fin antérieure au début n'est pas corrigée.
- GPS : 0,0 compte comme absent.
- Statut : le responsable indique les valeurs qui veulent dire complet, partiel ou refus. Une valeur non déclarée donne un statut vide. Sans variable de statut, tout est complet.
- Changer une fonction ou un format reconvertit les soumissions sans retélécharger.

### Connecteur CSPro
- Il se relie directement au serveur CSWeb. La base MySQL intermédiaire disparaît.
- Réglages d'une enquête : adresse du serveur, nom du dictionnaire, identifiants d'un compte CSWeb.
- Point de départ : `backend/scripts/sync_api_to_mysql.py`, qui demande un jeton puis télécharge les questionnaires. On reprend l'idée, pas le code tel quel.
- À vérifier sur un vrai serveur avant l'étape 3 : la version de CSWeb, les droits du compte, et que toutes les soumissions sont bien renvoyées (aucune limite cachée).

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
- PostgreSQL refuse le caractère nul (U+0000) et les demi-caractères Unicode isolés : ils sont retirés à la lecture, et la synchro compte les soumissions concernées.
- La synchro compte les lignes à statut non déclaré, à code agent inconnu, à date ou GPS illisible.

## 8. Contrôles qualité

Une petite fonction par règle : durée minimale, heures de travail, jours interdits, GPS hors zone, maximum par jour et par agent.

- Résultats possibles d'une règle : `reussi`, `echoue`, `a_evaluer`.
- `a_evaluer` : la donnée nécessaire est absente ou illisible (ex. pas de GPS). Un supérieur doit trancher à la main.
- La règle GPS utilise le rayon propre à la zone.
- Une soumission partielle n'est pas une soumission suspecte : les deux sont comptées à part.
- Changer une règle relance les contrôles sans retélécharger les données.

### Validité d'une soumission complète
| Résultat des règles actives | Validité |
|---|---|
| Toutes réussies | `valide` |
| Au moins une échouée | `invalide` |
| Aucune échouée, au moins une à évaluer | `a_evaluer` |

### Évaluation manuelle
- Un supérieur ayant le droit `evaluer_soumissions` valide ou rejette. La soumission devient `valide` ou `invalide`.
- Personne n'évalue ses propres soumissions.
- Un supérieur ayant le droit `valider_invalides` peut aussi valider une soumission `invalide`. L'échec de la règle reste visible.
- Un motif est obligatoire pour rejeter, et pour valider une soumission `invalide`.
- On garde qui a décidé, quand et pourquoi. L'historique n'est jamais effacé.
- Une nouvelle synchro ne supprime pas la décision. Si la soumission a changé à la source, les contrôles sont relancés et l'ancienne décision ne s'applique plus.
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
- En revenant en arrière sur une migration qui supprime `est_actif`, le mot de passe des comptes inactifs est remplacé par une valeur inutilisable, pour qu'ils restent bloqués.
- Les données présentes dans le dépôt (`frontend/src/mockdata`) servent uniquement aux tests.
- Les tests n'utilisent jamais de vraies données d'enquête.
