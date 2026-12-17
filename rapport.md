# Rapport : suivi des apprenants d'une plateforme de formation avec MongoDB et Redis

Binôme : Mouad Erraji et Abdelaziz Lahder
Module : Bases de données NoSQL, Master Data & IA, INPT

> **Usage de l'IA** : la partie 1 (MongoDB), sections 1 à 3 de ce rapport comprises, a été générée avec l'aide de Claude (IA d'Anthropic), puis relue et exécutée par Mouad. La partie Redis et l'intégration MongoDB–Redis ont été réalisées avec l'aide de GitHub Copilot, puis testées et vérifiées par Abdelaziz. Les chiffres cités viennent d'exécutions réelles ; les sorties sont conservées dans `resultats/`.

---

## 1. Introduction et objectif

Une plateforme en ligne propose des formations. Chaque formation est composée de modules, et chaque module contient des vidéos, parfois des exercices et parfois un quiz. La structure change d'un cours à l'autre : un cours peut avoir 3 modules, un autre 10, certains n'ont aucun exercice.

L'objectif du projet est de **suivre la progression de chaque apprenant** (quels modules il a suivis, combien de temps il y a passé, s'il a abandonné) et de **produire des statistiques pédagogiques** : taux de réussite des quiz, temps moyen par module, cours les plus abandonnés. On ajoute une recherche plein texte dans les cours, et, côté Redis, les sessions, la reprise de lecture, les classements et les compteurs de vues.

## 2. Choix des bases de données

**MongoDB** (base orientée documents) convient aux données principales :

- un cours est naturellement un document avec ses modules à l'intérieur, et chaque module avec ses vidéos et ses exercices ;
- la structure varie d'un cours à l'autre (nombre de modules, présence ou non d'exercices, champ `prerequis` seulement pour certains cours) : MongoDB n'impose pas de schéma fixe, donc on n'a pas besoin de colonnes vides comme en relationnel ;
- le pipeline d'agrégation permet de calculer les statistiques directement dans la base.

**Redis** (base clé-valeur en mémoire) convient aux données qui changent très souvent et qui doivent être lues très vite :

- les sessions, qui doivent disparaître toutes seules après un certain temps (`EXPIRE`) ;
- la position de reprise de lecture, mise à jour à chaque pause de vidéo ;
- les classements, que les sorted sets gardent triés en permanence ;
- les compteurs de vues, incrémentés de façon atomique avec `INCR`.

Les deux bases utilisent les mêmes identifiants (entiers) pour les cours et les apprenants, ce qui permet de passer de l'une à l'autre.

## 3. Partie MongoDB

### 3.1 Modèle de données

Base : `plateforme_formation`, 5 collections.

| Collection | Contenu | Imbriqué | Référencé |
|---|---|---|---|
| `cours` | `_id`, titre, catégorie, niveau, description, tags (tableau), date de création, `prerequis` (seulement niveau avancé) | `modules` : ordre, titre, durée prévue, `videos` (titre, durée), `exercices` (énoncé, difficulté, champ absent pour certains modules) | - |
| `quiz` | `_id`, titre | `questions` : énoncé, choix (tableau), bonne réponse | `cours` -> `cours._id` ; `module` = ordre du module dans le cours |
| `apprenants` | `_id`, nom, email, pays, date d'inscription | - | - |
| `inscriptions` | date, statut (`en_cours`, `termine`, `abandonne`) | `modules_suivis` : ordre, temps passé en minutes, terminé (booléen) | `apprenant` -> `apprenants._id` ; `cours` -> `cours._id` |
| `soumissions` | score (en %), réussi (booléen), date | - | `apprenant`, `quiz`, `cours` |

Schéma simplifié :

```
cours ─┬─ modules[] ─┬─ videos[]          (imbriqué)
       │             └─ exercices[]       (imbriqué, parfois absent)
       │
quiz ──┼─ questions[]                     (imbriqué)
       └─ cours  ──────────> cours._id    (référence)

apprenants

inscriptions ─┬─ modules_suivis[]         (imbriqué)
              ├─ apprenant ────> apprenants._id
              └─ cours ────────> cours._id

soumissions ──┬─ apprenant ────> apprenants._id
              ├─ quiz ─────────> quiz._id
              └─ cours ────────> cours._id
```

**Justification des choix (imbrication ou référence)**

- **Modules, vidéos et exercices imbriqués dans le cours** : ils n'existent pas sans le cours, ils sont toujours lus avec lui, et leur nombre est petit et borné (au plus 10 modules et 4 vidéos par module). Un seul `find` suffit pour afficher un cours complet.
- **Quiz dans une collection à part, avec une référence vers le cours** : les quiz sont lus séparément (au moment où l'apprenant le passe) et les soumissions doivent pouvoir pointer vers un quiz précis. Les mettre dans le cours alourdirait chaque lecture du catalogue. Les questions, elles, sont imbriquées dans le quiz, car elles ne sont jamais lues seules.
- **Apprenants à part** : un apprenant suit plusieurs cours ; l'imbriquer dans chaque inscription dupliquerait ses informations.
- **Inscriptions à part, avec références vers l'apprenant et le cours** : c'est une relation plusieurs-à-plusieurs (5 000 apprenants, 100 cours). Imbriquer les inscriptions dans le cours donnerait des documents qui grossissent sans limite (le cours le plus suivi, le cours 65, a 299 inscriptions). En revanche, `modules_suivis` est imbriqué dans l'inscription : sa taille est bornée par le nombre de modules du cours et il est toujours lu avec l'inscription.
- **Soumissions à part** : c'est la collection la plus volumineuse (près de 40 000 documents) et elle grandit à chaque quiz passé. On l'interroge surtout par quiz pour les statistiques, ce qu'un index sur `quiz` rend rapide.
- **Identifiants entiers** pour `cours`, `quiz` et `apprenants` (au lieu des ObjectId) : c'est plus lisible et cela donne des clés Redis simples comme `classement:12`. Les inscriptions et les soumissions gardent l'ObjectId automatique.

Exemples de documents réels (extraits obtenus avec `findOne`) :

```js
// cours (seuls les 2 premiers modules sur 9 sont affichés, avec $slice)
{
  _id: 1, titre: 'MongoDB : projets guidés', categorie: 'Données', niveau: 'intermediaire',
  description: 'Ce cours de niveau intermediaire présente MongoDB. Il contient 9 modules avec des vidéos et des exercices.',
  tags: ['mongodb', 'débutant', 'projet', 'théorie'],
  date_creation: ISODate('2023-03-07T22:31:00.000Z'),
  modules: [
    { ordre: 1, titre: 'Concepts importants', duree_prevue: 70,
      videos: [ { titre: 'Vidéo 1 : concepts importants', duree_minutes: 9 }, ... ],
      exercices: [ { enonce: 'Exercice 1 sur MongoDB', difficulte: 2 }, ... ] },
    { ordre: 2, titre: 'Bonnes pratiques', duree_prevue: 67, videos: [ ... ], exercices: [ ... ] }
  ]
}

// quiz
{ _id: 1, cours: 1, module: 6, titre: 'Quiz MongoDB : projets guidés - module 6',
  questions: [ { enonce: 'Question 1 sur « Erreurs fréquentes »',
                 choix: ['Réponse A', 'Réponse B', 'Réponse C', 'Réponse D'],
                 bonne_reponse: 'Réponse D' }, ... ] }

// apprenant
{ _id: 1, nom: 'Youssef Benali', email: 'youssef.benali1@exemple.com', pays: 'Belgique',
  date_inscription: ISODate('2024-06-12T10:32:00.000Z') }

// inscription (abandon au module 7)
{ apprenant: 1, cours: 30, date: ISODate('2024-07-25T06:42:00.000Z'), statut: 'abandonne',
  modules_suivis: [ { ordre: 1, temps_minutes: 71, termine: true },
                    { ordre: 2, temps_minutes: 49, termine: true },
                    ...
                    { ordre: 7, temps_minutes: 45, termine: false } ] }

// soumission
{ apprenant: 1, quiz: 64, cours: 18, score: 100, reussi: true, date: ISODate('2024-07-11T03:37:00.000Z') }
```

### 3.2 Génération des données

Script : `mongodb/generer_donnees.py` (Python avec `random`, `datetime`, `json`, `os` et `pymongo`).

- Les noms, titres et pays viennent de petites listes écrites dans le code (25 sujets, 5 suffixes de titre, 25 prénoms, 20 noms...).
- La graine est fixée (`random.seed(42)`) : deux exécutions donnent exactement les mêmes données. Nous l'avons vérifié en relançant le script : mêmes comptages et mêmes résultats d'agrégation.
- Le script vide les 5 collections (`drop`) avant d'insérer, on peut donc le relancer.
- Les insertions se font avec `insert_many` par paquets de 1 000 documents.
- Pour que les statistiques soient différentes d'un cours à l'autre, chaque cours reçoit des paramètres cachés (non stockés) : un taux d'abandon entre 5 % et 50 %, une « facilité » qui fixe la probabilité de bien répondre aux questions, une vitesse qui multiplie le temps passé, et une popularité qui fait que certains cours ont beaucoup plus d'inscrits que d'autres.
- Règles de cohérence : un apprenant ne passe le quiz d'un module que s'il a terminé ce module ; une inscription abandonnée a son dernier module non terminé ; une inscription terminée a tous ses modules terminés ; le score est le pourcentage de bonnes réponses et le quiz est réussi à partir de 60 %.

Sortie réelle du script (`resultats/generation.txt`) :

```
Terminé. Nombre de documents :
  cours : 100
  quiz : 395
  apprenants : 5000
  inscriptions : 14914
  soumissions : 39786
Fichiers data/ids_apprenants.txt et data/cours.json écrits.
```

La génération complète prend environ 2 à 3 secondes.

Quelques chiffres sur les données obtenues (requêtes `countDocuments` et agrégations simples) :

| Mesure | Valeur |
|---|---|
| Inscriptions par apprenant (moyenne) | 14 914 / 5 000 = 2,98 |
| Modules par cours | de 3 à 10, moyenne 6,84 |
| Cours avec au moins un exercice | 73 (donc 27 cours sans aucun exercice) |
| Cours avec un champ `prerequis` | 42 |
| Inscriptions `termine` | 5 907 (39,6 %) |
| Inscriptions `en_cours` | 4 857 (32,6 %) |
| Inscriptions `abandonne` | 4 150 (27,8 %) |
| Soumissions réussies | 25 985 sur 39 786 (65,3 %) |

Le script écrit aussi pour la partie 2 : `data/ids_apprenants.txt` (5 000 lignes) et `data/cours.json` (100 cours avec identifiant, titre et nombre de modules).

### 3.3 Agrégations

Les trois agrégations sont dans `mongodb/aggregations/` et se lancent avec `mongosh` (voir le README). En plus des étapes vues en cours (`$match`, `$group`, `$project`, `$unwind`, `$lookup`, `$sort`, `$limit`), nous utilisons quelques opérateurs de calcul à l'intérieur de ces étapes : `$sum`, `$avg`, `$cond`, `$eq`, `$divide`, `$multiply` et `$round` (pour arrondir à une décimale). `$cond` et `$round` n'ont peut-être pas été vus en cours ; ils servent seulement à compter les réussites et à arrondir les pourcentages.

#### a) Taux de réussite par quiz

Fichier : `taux_reussite_quiz.js`. Pipeline sur `soumissions` :

1. `$group` par quiz : nombre de soumissions, nombre de réussites (`$sum` de `$cond: ["$reussi", 1, 0]`), score moyen ;
2. `$match` : on garde les quiz avec au moins 20 soumissions ;
3. `$lookup` vers `quiz` pour récupérer le titre, puis `$unwind` ;
4. `$project` : calcul du taux de réussite en pourcentage ;
5. `$sort` par taux (puis par nombre de soumissions en cas d'égalité) et `$limit 10`.

Le script affiche les 10 quiz les plus réussis et les 10 les moins réussis. Sur l'ensemble, 395 quiz ont été passés et le taux global de réussite est de 65,3 %.

10 quiz les plus réussis (résultat réel) :

| Quiz | Titre | Soumissions | Réussites | Taux (%) | Score moyen |
|---|---|---|---|---|---|
| 162 | Quiz Probabilités : projets guidés - module 1 | 118 | 118 | 100 | 86,3 |
| 130 | Quiz Analyse de données : cours complet - module 5 | 76 | 76 | 100 | 91,3 |
| 131 | Quiz Analyse de données : cours complet - module 7 | 67 | 67 | 100 | 93,1 |
| 37 | Quiz Vision par ordinateur : les bases - module 9 | 52 | 52 | 100 | 83,9 |
| 260 | Quiz Bases de données SQL : cours complet - module 1 | 52 | 52 | 100 | 88 |
| 124 | Quiz Sécurité des systèmes : niveau avancé - module 1 | 45 | 45 | 100 | 87,4 |
| 133 | Quiz Analyse de données : cours complet - module 9 | 45 | 45 | 100 | 87 |
| 380 | Quiz Algorithmique : cours complet - module 7 | 36 | 36 | 100 | 80,6 |
| 346 | Quiz Python : niveau avancé - module 8 | 121 | 120 | 99,2 | 86,9 |
| 303 | Quiz Excel avancé : niveau avancé - module 9 | 88 | 87 | 98,9 | 86,6 |

10 quiz les moins réussis (résultat réel) :

| Quiz | Titre | Soumissions | Réussites | Taux (%) | Score moyen |
|---|---|---|---|---|---|
| 273 | Quiz Réseaux informatiques : niveau avancé - module 2 | 142 | 15 | 10,6 | 38,2 |
| 294 | Quiz Java : cours complet - module 7 | 62 | 7 | 11,3 | 35,5 |
| 119 | Quiz Traitement du langage naturel : niveau avancé - module 8 | 69 | 8 | 11,6 | 35,7 |
| 16 | Quiz MongoDB : mise en pratique - module 3 | 80 | 10 | 12,5 | 37,3 |
| 14 | Quiz MongoDB : mise en pratique - module 1 | 101 | 13 | 12,9 | 36,1 |
| 117 | Quiz Traitement du langage naturel : niveau avancé - module 6 | 99 | 13 | 13,1 | 32,3 |
| 116 | Quiz Traitement du langage naturel : niveau avancé - module 4 | 121 | 16 | 13,2 | 34,1 |
| 272 | Quiz Réseaux informatiques : niveau avancé - module 1 | 152 | 21 | 13,8 | 37,8 |
| 330 | Quiz Vision par ordinateur : mise en pratique - module 3 | 71 | 10 | 14,1 | 36,3 |
| 328 | Quiz Vision par ordinateur : mise en pratique - module 1 | 132 | 19 | 14,4 | 36,7 |

On remarque que les quiz d'un même cours se retrouvent ensemble (par exemple trois quiz de « Traitement du langage naturel : niveau avancé ») : c'est attendu, puisque la difficulté a été tirée par cours lors de la génération. Dans un cas réel, ce résultat signalerait un cours dont les quiz sont trop difficiles ou mal expliqués.

#### b) Temps moyen passé par module

Fichier : `temps_moyen_module.js`. Pipeline sur `inscriptions` :

1. `$unwind` sur `modules_suivis` : un document par module suivi ;
2. `$group` par `{ cours, module }` : temps moyen (`$avg`) et nombre d'apprenants ;
3. `$sort` par temps moyen décroissant et `$limit 10` ;
4. `$lookup` vers `cours` pour le titre, puis `$project`.

Il y a 684 couples (cours, module) suivis, donc le script affiche les 10 modules les plus longs, puis le détail d'un cours.

10 modules avec le temps moyen le plus élevé (résultat réel, tous modules suivis, terminés ou non) :

| Cours | Titre du cours | Module | Temps moyen (min) | Apprenants |
|---|---|---|---|---|
| 49 | Linux : mise en pratique | 4 | 173 | 146 |
| 49 | Linux : mise en pratique | 1 | 166,8 | 185 |
| 35 | Docker et conteneurs : niveau avancé | 4 | 162,6 | 85 |
| 59 | Excel avancé : les bases | 4 | 156,8 | 162 |
| 66 | Traitement du langage naturel : projets guidés | 8 | 154,5 | 134 |
| 88 | Python : niveau avancé | 5 | 153,4 | 170 |
| 60 | Visualisation de données : les bases | 6 | 150,2 | 52 |
| 49 | Linux : mise en pratique | 6 | 150,1 | 127 |
| 92 | Algorithmique : niveau avancé | 3 | 142,3 | 210 |
| 3 | Développement web : les bases | 1 | 142,2 | 173 |

Détail du cours 1 (« MongoDB : projets guidés »), seulement les modules terminés (`$match` après le `$unwind`), comparé à la durée prévue lue dans le document du cours :

| Module | Temps moyen réel (min) | Durée prévue (min) | Apprenants |
|---|---|---|---|
| 1 | 69,2 | 70 | 213 |
| 2 | 64,4 | 67 | 202 |
| 3 | 69,4 | 70 | 182 |
| 4 | 93,2 | 92 | 169 |
| 5 | 54,4 | 55 | 152 |
| 6 | 66,7 | 66 | 136 |
| 7 | 50,6 | 53 | 127 |
| 8 | 43,4 | 44 | 113 |
| 9 | 66,6 | 68 | 96 |

Le nombre d'apprenants baisse de module en module (213 au module 1, 96 au module 9) : c'est l'effet des abandons et des apprenants encore en cours. Pour ce cours, le temps réel est proche de la durée prévue ; pour d'autres (comme le cours 49), il est bien plus élevé, car la vitesse a été tirée au hasard par cours.

#### c) Cours les plus abandonnés

Fichier : `cours_abandonnes.js`. Pipeline sur `inscriptions` :

1. `$group` par cours : nombre d'inscriptions et nombre d'abandons (`$sum` de `$cond` sur `statut == "abandonne"`) ;
2. `$match` : au moins 30 inscriptions, pour que le pourcentage ait un sens ;
3. `$project` : pourcentage d'abandon ;
4. `$sort` décroissant et `$limit 10` ;
5. `$lookup` vers `cours` pour le titre.

Total : 4 150 abandons sur 14 914 inscriptions (`countDocuments`).

Top 10 (résultat réel) :

| Rang | Cours | Titre | Inscriptions | Abandons | Abandon (%) |
|---|---|---|---|---|---|
| 1 | 21 | Git et GitHub : mise en pratique | 181 | 102 | 56,4 |
| 2 | 14 | Deep learning : les bases | 132 | 74 | 56,1 |
| 3 | 68 | Bases de données SQL : cours complet | 54 | 30 | 55,6 |
| 4 | 62 | Git et GitHub : niveau avancé | 191 | 96 | 50,3 |
| 5 | 93 | Communication professionnelle : cours complet | 221 | 111 | 50,2 |
| 6 | 38 | Big Data avec Spark : niveau avancé | 102 | 51 | 50 |
| 7 | 46 | Communication professionnelle : mise en pratique | 80 | 40 | 50 |
| 8 | 100 | Gestion de projet agile : projets guidés | 211 | 101 | 47,9 |
| 9 | 63 | Excel avancé : mise en pratique | 65 | 31 | 47,7 |
| 10 | 24 | Analyse de données : niveau avancé | 241 | 111 | 46,1 |

On aurait pu trier par nombre d'abandons, mais les cours les plus populaires seraient alors toujours en tête. Le pourcentage permet de comparer les cours entre eux ; le nombre absolu est affiché à côté.

### 3.4 Recherche plein texte

Fichier : `mongodb/recherche.js`.

Index texte créé sur les trois champs :

```js
db.cours.createIndex(
  { titre: "text", description: "text", tags: "text" },
  { name: "index_texte_cours", default_language: "french" }
);
```

L'option `default_language: "french"` fait que les mots vides français (« de », « la »...) sont ignorés et que les mots sont ramenés à leur racine. L'index texte ignore aussi les accents (« avancé » et « avance » sont équivalents). La recherche utilise `$text` et le tri se fait par score de pertinence (`{ score: { $meta: "textScore" } }`), avec les 5 premiers résultats (en cas d'égalité de score, on trie par `_id` pour que l'ordre soit toujours le même). `$text` et `$meta` sont des opérateurs propres à la recherche texte, que nous signalons au cas où ils n'auraient pas été vus en cours.

Résultats réels des 3 exemples :

**Exemple 1 : plusieurs mots, `"données visualisation"`**. Un cours qui contient au moins un des mots est trouvé : **12 cours**. Les 5 premiers sont les cinq cours « Visualisation de données » (score entre 3,84 et 3,93), car ils contiennent les deux mots dans le titre, la description et les tags. Les autres cours trouvés (« Analyse de données », « Bases de données SQL »...) ne contiennent que le mot « données » et ont un score plus faible.

| _id | Titre | Score |
|---|---|---|
| 60 | Visualisation de données : les bases | 3,93 |
| 28 | Visualisation de données : projets guidés | 3,85 |
| 84 | Visualisation de données : niveau avancé | 3,85 |
| 50 | Visualisation de données : mise en pratique | 3,84 |
| 52 | Visualisation de données : cours complet | 3,84 |

**Exemple 2 : expression exacte, `"\"apprentissage automatique\""`**. Les guillemets imposent l'expression entière : **4 cours** trouvés.

| _id | Titre | Score |
|---|---|---|
| 56 | Apprentissage automatique : les bases | 3,92 |
| 97 | Apprentissage automatique : projets guidés | 3,85 |
| 5 | Apprentissage automatique : mise en pratique | 3,84 |
| 34 | Apprentissage automatique : niveau avancé | 3,84 |

**Exemple 3 : exclusion, `"docker -avancé"`**. Le signe `-` retire les cours qui contiennent « avancé ». Il existe 4 cours Docker ; deux sont exclus : le cours 35 (titre et niveau avancés) et le cours 37, qui a le tag « avancé » (les tags sont tirés au hasard, voir les limites). **2 cours** trouvés :

| _id | Titre | Score |
|---|---|---|
| 48 | Docker et conteneurs : mise en pratique | 1,92 |
| 75 | Docker et conteneurs : projets guidés | 1,92 |

### 3.5 Index et performance

Fichier : `mongodb/index.js`. Le script supprime d'abord les index (sauf `_id`) pour partir de zéro, puis compare chaque requête avant et après la création de l'index avec `explain("executionStats")`, comme dans le TP sur les index.

**Requête 1** : les abandons d'un cours, `db.inscriptions.find({ cours: 26, statut: "abandonne" })`. Index créé : `{ cours: 1, statut: 1 }` (index composé, utile aussi pour l'agrégation des abandons).

| | Étapes du plan | nReturned | totalKeysExamined | totalDocsExamined | executionTimeMillis |
|---|---|---|---|---|---|
| Avant | COLLSCAN | 91 | 0 | 14 914 | 9 |
| Après | IXSCAN puis FETCH | 91 | 91 | 91 | 1 |

**Requête 2** : les soumissions d'un quiz, `db.soumissions.find({ quiz: 325 })`. Index créé : `{ quiz: 1 }`.

| | Étapes du plan | nReturned | totalKeysExamined | totalDocsExamined | executionTimeMillis |
|---|---|---|---|---|---|
| Avant | COLLSCAN | 150 | 0 | 39 786 | 17 |
| Après | IXSCAN puis FETCH | 150 | 150 | 150 | 1 |

Sans index, MongoDB lit toute la collection (COLLSCAN : 14 914 ou 39 786 documents examinés) pour n'en garder qu'une centaine. Avec l'index, il ne lit que les entrées d'index qui correspondent, puis les documents trouvés : le nombre de documents examinés devient égal au nombre de documents renvoyés. Les temps sont petits car les collections tiennent en mémoire, mais l'écart grandirait avec le volume ; le nombre de documents examinés est l'indicateur le plus fiable. Les temps varient légèrement d'une exécution à l'autre.

Autres index créés par le script :

| Collection | Index | Utilité |
|---|---|---|
| `inscriptions` | `{ statut: 1 }` | compter les abandons (`countDocuments({ statut: "abandonne" })`) |
| `inscriptions` | `{ apprenant: 1 }` | retrouver les cours d'un apprenant (suivi de progression) |
| `soumissions` | `{ apprenant: 1 }` | retrouver les résultats d'un apprenant |
| `quiz` | `{ cours: 1 }` | retrouver les quiz d'un cours |
| `cours` | index texte | recherche plein texte (section 3.4) |

Remarque : les agrégations a) et c) commencent par un `$group` sur toute la collection, sans `$match` au début ; elles lisent donc tous les documents de toute façon, et l'index aide surtout les requêtes filtrées (comme les deux ci-dessus, ou le `$match: { cours: 1 }` de l'agrégation b).

Le script utilise aussi `dropIndexes()` et `getIndexes()`, qui servent seulement à repartir de zéro et à afficher les index.

### 3.6 Conditions d'exécution

Toutes les commandes ont été exécutées le 13 décembre 2026 avec Docker Desktop, MongoDB 7 (image `mongo:7`) et Python 3.13. Sur la machine utilisée, d'autres conteneurs de TP occupaient déjà les ports 27017 et 6379 ; pour ne pas les arrêter, nous avons lancé les conteneurs du projet sur les ports 27018 et 6380 (en surchargeant les ports au lancement, sans modifier `docker-compose.yml`) et passé `MONGO_URI=mongodb://localhost:27018` au script Python. Les scripts `mongosh` ont été lancés à l'intérieur du conteneur avec `docker exec`. Le fichier `docker-compose.yml` du dépôt garde les ports par défaut.

## 4. Partie Redis

Redis complète MongoDB pour les informations temporaires ou fréquemment modifiées qui doivent être lues rapidement. MongoDB conserve les données principales et historiques (cours, apprenants, inscriptions et soumissions) ; Redis sert ici au suivi en temps réel : sessions, reprise de lecture, classement et vues. Les identifiants entiers sont partagés entre les deux bases, ce qui facilite leur correspondance.

### 4.1 Sessions

Les sessions sont stockées dans un hash `session:<id_apprenant>` avec l'identifiant de l'apprenant et la date/heure de début. `EXPIRE` leur donne une durée de vie de 1 800 secondes par défaut ; Redis les supprime ensuite automatiquement. `lire_session` utilise `HGETALL` et `TTL` pour renvoyer le contenu et le temps restant. Si la clé n'existe plus, on obtient un hash vide et un TTL de `-2`.

```redis
HSET session:42 apprenant 42 debut "2026-12-13 12:00:00"
EXPIRE session:42 1800
HGETALL session:42
TTL session:42
```

### 4.2 Reprise de lecture

La position de lecture est conservée dans un hash `reprise:<id_apprenant>:<id_cours>`. Les champs `module` et `minute` indiquent où l'apprenant s'est arrêté. Un nouvel `HSET` remplace la position précédente ; `HGETALL` renvoie un dictionnaire vide si aucune reprise n'a été enregistrée.

```redis
HSET reprise:42:7 module 3 minute 12
HGETALL reprise:42:7
```

### 4.3 Classement par cours

Chaque cours possède un sorted set `classement:<id_cours>` : l'identifiant de l'apprenant est le membre et son score correspond à ses points. `ZINCRBY` ajoute les points reçus. `ZREVRANGE` lit les dix meilleurs scores, tandis que `ZREVRANK` et `ZSCORE` donnent le rang et le score d'un apprenant. Le rang Redis commence à zéro ; le programme ajoute donc 1 pour renvoyer un rang commençant à 1. Un apprenant absent renvoie `(None, None)`.

```redis
ZINCRBY classement:7 100 42
ZREVRANGE classement:7 0 9 WITHSCORES
ZREVRANK classement:7 42
ZSCORE classement:7 42
```

### 4.4 Compteurs de vues

Un compteur est une chaîne `vues:<id_cours>`, initialisée à zéro lors du chargement des cours. `INCR` ajoute atomiquement une vue ; `GET` récupère sa valeur, convertie en entier par Python. `charger_donnees_depart` lit les 100 cours de `data/cours.json`, crée leurs hashes `cours:<id>` avec `titre` et `nb_modules`, et initialise chaque compteur de vues.

```redis
HGETALL cours:7
GET vues:7
INCR vues:7
GET vues:7
```

Les structures de données sont donc les hashes pour les cours, les sessions et les reprises, les sorted sets pour les classements, et les chaînes pour les compteurs. Les commandes `HSET`, `HGETALL`, `EXPIRE`, `TTL`, `ZINCRBY`, `ZREVRANGE`, `ZREVRANK`, `ZSCORE`, `SET`, `GET` et `INCR` sont utilisées par le programme.

**Résultats réels.** Avec les conteneurs MongoDB et Redis du projet démarrés, `python redis/redis_partie2.py` a confirmé la connexion, la présence de 5 000 identifiants d'apprenants et de 100 cours. `python redis/test_partie2.py` s'est terminé par :

```
Résultat : 15 OK, 0 erreur(s)
```

La sortie des commandes de la partie Redis est conservée dans `resultats/redis_partie2.txt`. Les tests vérifient le chargement des cours et compteurs, la création et la lecture des sessions, les reprises, le top 10 et les rangs, ainsi que l'incrément et la lecture des vues.

Quelques vérifications manuelles réelles avec `redis-cli` :

```text
> PING
PONG
> HGETALL cours:1
titre
MongoDB : projets guidés
nb_modules
9
> GET vues:1
5
> ZREVRANK classement:50 43
0
> ZSCORE classement:50 43
755
```

Le top 10 et le nombre de soumissions marquées sont consignés dans `resultats/synchronisation_mongodb.txt`.

### 4.5 Intégration MongoDB–Redis

L'intégration facultative lit la structure réelle des collections `soumissions` et `quiz`. Une soumission contient un `_id` MongoDB, `apprenant`, `quiz`, `cours`, `score`, `reussi` et `date` ; le cours est retrouvé à partir de `quiz.cours`, en reliant `soumissions.quiz` à `quiz._id`. Seules les soumissions avec `reussi: true` sont retenues. MongoDB reste en lecture seule : les identifiants d'apprenants et les scores sont envoyés dans Redis sous la clé existante `classement:<id_cours>`, avec `ZINCRBY`.

Pour rendre les relances idempotentes, un script Lua côté Redis appelle `SADD` pour ajouter l'identifiant unique de la soumission à l'ensemble `synchronisation:soumissions:traitees`. `SADD` renvoie `1` uniquement si ce membre n'existait pas ; dans ce cas seulement, Lua appelle `ZINCRBY` pour incrémenter le classement. Le script Lua étant exécuté atomiquement par Redis, deux synchronisations concurrentes ne peuvent pas compter deux fois la même soumission. Si l'identifiant est déjà présent, le score n'est pas ajouté. Les marqueurs et les classements Redis doivent être conservés ensemble.

```bash
python redis/synchronisation_mongodb.py
python redis/synchronisation_mongodb.py --cours 1 2 3
python redis/test_synchronisation_mongodb.py
```

Le test d'intégration vérifie les connexions à MongoDB et Redis, compare les apports avec une agrégation MongoDB indépendante qui relie les quiz à leurs cours, confirme que chaque soumission réussie est marquée et relance la synchronisation pour détecter tout double comptage.

**Résultats réels.** MongoDB et Redis ont répondu au test de connexion. Sur les 39 786 soumissions, 25 985 étaient réussies ; la première synchronisation en a ajouté 25 985 et la seconde zéro. Le test d'intégration a réussi ses 9 vérifications : connexions, correspondance des scores avec MongoDB, marquage des soumissions réussies, exclusion des échecs et absence de double comptage au second passage. Les 15 tests Redis initiaux restent à `15 OK, 0 erreur(s)`. Les sorties de synchronisation, de ces neuf vérifications et de Redis CLI sont dans `resultats/synchronisation_mongodb.txt`.

Les trois classements affichés par l'exécution réelle sont :

| Rang | Cours 50 : apprenant (points) | Cours 88 : apprenant (points) | Cours 66 : apprenant (points) |
|---:|---:|---:|---:|
| 1 | 43 (755) | 1300 (700) | 2865 (567) |
| 2 | 1743 (750) | 4983 (683) | 806 (530) |
| 3 | 792 (743) | 41 (683) | 803 (530) |
| 4 | 832 (741) | 334 (683) | 435 (530) |
| 5 | 1572 (741) | 1398 (683) | 3088 (530) |
| 6 | 1809 (738) | 1202 (683) | 2624 (530) |
| 7 | 2605 (735) | 1167 (683) | 4846 (517) |
| 8 | 3187 (733) | 909 (667) | 33 (517) |
| 9 | 1868 (733) | 4768 (667) | 3648 (514) |
| 10 | 4533 (730) | 4388 (667) | 4152 (513) |

**Pourquoi utiliser les deux bases ?** MongoDB convient aux documents métier détaillés et aux agrégations sur les données persistantes. Redis fournit des opérations rapides et directes pour l'état temporaire, les compteurs atomiques et les classements déjà triés. Les deux systèmes sont complémentaires : Redis ne remplace pas l'historique et les documents conservés dans MongoDB, et leurs identifiants communs relient le suivi temps réel aux données de la plateforme.

## 5. Conclusion et limites

Ce projet met en pratique deux modèles NoSQL complémentaires sur une plateforme de formation. MongoDB conserve les documents métier et leurs relations par identifiants, permet d'imbriquer les modules et leurs contenus dans les cours, et exécute les agrégations statistiques. Redis prend en charge les états éphémères et les opérations fréquentes : expiration des sessions, reprise de lecture, compteurs atomiques et classements triés. L'intégration des soumissions réussies illustre le transfert ciblé de données entre les deux bases, sans modifier la source MongoDB.

Les données sont toutefois synthétiques : les tendances observées dépendent des paramètres aléatoires de génération et ne décrivent pas de vrais apprenants. Les questions et réponses des quiz sont fictives, chaque apprenant ne passe chaque quiz qu'une seule fois, et les tags secondaires peuvent être incohérents avec le niveau d'un cours. Enfin, les scores Redis sont une projection recalculable de soumissions réussies ; dans cette version, la clé des identifiants déjà traités doit rester cohérente avec les sorted sets afin de garantir l'idempotence lors des relances.
