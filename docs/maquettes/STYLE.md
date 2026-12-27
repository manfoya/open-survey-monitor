# Style de l'interface : « carnet de terrain »

Les images sont dans `images/`, le code des maquettes dans `code/`. Ce code sert de référence
pour les tailles, les couleurs et la disposition. Il utilise un petit langage de maquette
(`{{ }}`, `sc-if`, `sc-for`) : ne pas le copier tel quel, le réécrire en composants React.
Toutes les données des maquettes sont fictives et ne doivent pas arriver dans le code.

## Couleurs
Une seule couleur pour l'application, et trois couleurs qui ont toujours le même sens.

| Rôle | Valeur |
|---|---|
| Couleur de l'application (barre, onglet actif, cases cochées, barres de quota) | `#0b5a66` |
| Encre (texte, bordures fortes, bouton principal) | `#12323a` |
| Texte secondaire | `#45636b` |
| Fond léger (ligne choisie, en-tête de tableau, lignes du carnet) | `#d8ebec` |
| Filet entre deux lignes | `#9cc6ca` |
| À évaluer | `#ffe08a` en fond, encre dessus |
| Encadré du problème d'une fiche | `#ffe9a8` |
| À évaluer, dans une barre de quota | `#ffd257` |
| Valide, réussi | `#17603a` |
| Invalide, rejeté, action de retrait | `#a3161a` |

L'état est toujours écrit en toutes lettres : la couleur seule ne suffit pas.

## Lettres
- Titres, numéros et boutons : Zilla Slab (500, 700).
- Le reste : Atkinson Hyperlegible (400, 700).
- Texte courant 16 px, jamais moins de 15 px, sauf mention du fond de carte.
- Servir les polices depuis l'application (`next/font`), sans appel à Google au chargement.

## Formes
- Coins droits, bordures de 2 px couleur encre, aucune ombre, aucun dégradé décoratif, aucune icône décorative.
- Fond ligné comme un cahier dans les panneaux de détail (une ligne tous les 34 px).
- Numéro de fiche dans des cases, état de la fiche sous forme de tampon légèrement penché.
- Boutons et champs : 44 px de haut au minimum.
- Pas de thème sombre pour l'instant.

## Disposition
| Largeur | Navigation | Contenu |
|---|---|---|
| moins de 700 px | bouton ☰ et menu latéral, fermé après un choix, un appui à côté ou Échap | une colonne ; liste puis détail |
| de 700 à 1099 px | onglets sous la barre | deux colonnes ou détail en dessous |
| 1100 px et plus | onglets dans la barre | deux ou trois colonnes |

- Toutes les pages marchent aux trois tailles, pour tous les niveaux.
- Onglets, toujours dans cet ordre : Suivi, À évaluer, Fiches, Carte, Quotas, Équipe, Messages, Réglages.
- Le portail admin a une barre blanche, pour ne pas le confondre avec une enquête.

## Tout est dynamique
- Les onglets et les boutons dépendent des droits renvoyés par le serveur, jamais du nom d'un niveau. Un bouton interdit n'est pas affiché.
- Noms des niveaux, zones, agents, règles, variables et libellés viennent du serveur.
- Numéro d'une fiche : son `id`. `id_source` seulement dans le détail.
- Prévoir pour chaque page : chargement, liste vide, erreur, enquête terminée (lecture seule).
- Si une décision n'arrive pas au serveur : « Décision non enregistrée, réessayez. »

## Textes
Français simple, phrases courtes. Un bouton dit ce qu'il fait (« Valider la fiche »).
