# Plateforme de formation en ligne : suivi des apprenants avec MongoDB et Redis

Projet du module Bases de données NoSQL (Master Data & IA, INPT).

Binôme : **Mouad Erraji** et **Abdelaziz Lahder**

Une plateforme propose des formations composées de modules, vidéos, quiz et exercices, dont la structure varie d'un cours à l'autre. MongoDB stocke les cours (avec leurs modules imbriqués), les quiz, les apprenants, les inscriptions et les soumissions. Redis gère les sessions, la reprise de lecture, les classements par cours et les compteurs de vues. L'objectif est de suivre la progression de chaque apprenant et de produire des statistiques pédagogiques.

## Outils utilisés

- MongoDB 7 et Redis 7, lancés avec Docker (`docker-compose`).
- `mongosh` pour les agrégations, la recherche et les index.
- Python 3 avec `pymongo`, `redis` et les modules standard Python.
- **Intelligence artificielle** : la partie 1 (MongoDB) et le squelette initial de la partie 2 ont été générés avec l'aide de Claude (IA d'Anthropic), puis relus et exécutés par Mouad. La partie Redis et l'intégration MongoDB–Redis ont été réalisées avec l'aide de GitHub Copilot, puis testées et vérifiées par Abdelaziz ; les résultats présentés dans le rapport viennent de vraies exécutions.

## Arborescence

```
.
├── docker-compose.yml      lance MongoDB (port 27017) et Redis (port 6379)
├── requirements.txt        dépendances Python (pymongo, redis)
├── mongodb/                partie 1 : génération des données et scripts mongosh
│   ├── generer_donnees.py  crée les 100 cours, 5 000 apprenants, inscriptions, quiz et soumissions
│   ├── aggregations/       les 3 agrégations demandées (un fichier .js chacune)
│   ├── recherche.js        index texte et recherche plein texte dans les cours
│   └── index.js            index et comparaison explain avant / après
├── data/                   fichiers produits par la partie 1 pour remplir Redis
├── resultats/              sorties réelles des scripts, copiées dans le rapport
├── redis/                  partie 2 : fonctions Redis, synchronisation MongoDB et tests
└── rapport.md              le rapport du projet
```

- `mongodb/` contient tout le code de la partie MongoDB.
- `data/` contient `ids_apprenants.txt` (les 5 000 identifiants) et `cours.json` (identifiant, titre et nombre de modules de chaque cours).
- `resultats/` garde la sortie de chaque script, telle qu'obtenue lors de notre exécution.
- `redis/` contient l'implémentation Redis, les tests et la synchronisation MongoDB–Redis.

## Modèle de données (résumé)

| Collection | Nb de documents | Contenu | Imbriqué | Référencé |
|---|---|---|---|---|
| `cours` | 100 | titre, catégorie, niveau, description, tags, (prerequis) | `modules` -> `videos`, `exercices` | - |
| `quiz` | 395 | titre, questions (énoncé, choix, bonne réponse) | `questions` | `cours` (-> `cours._id`), `module` (ordre du module) |
| `apprenants` | 5 000 | nom, email, pays, date d'inscription | - | - |
| `inscriptions` | 14 914 | date, statut (`en_cours`, `termine`, `abandonne`) | `modules_suivis` (ordre, temps, terminé) | `apprenant`, `cours` |
| `soumissions` | 39 786 | score, réussi, date | - | `apprenant`, `quiz`, `cours` |

La justification de chaque choix est dans le rapport (section 3.1).

## Comment lancer le projet

Depuis la racine du dépôt :

```bash
# 1. lancer MongoDB et Redis
docker compose up -d

# 2. installer les dépendances Python
pip install -r requirements.txt

# 3. générer les données (vide les collections puis les remplit, environ 3 secondes)
python mongodb/generer_donnees.py

# 4. lancer les scripts mongosh (le dossier mongodb/ est monté dans le conteneur sous /scripts)
docker exec nosql_mongodb mongosh --quiet /scripts/aggregations/taux_reussite_quiz.js
docker exec nosql_mongodb mongosh --quiet /scripts/aggregations/temps_moyen_module.js
docker exec nosql_mongodb mongosh --quiet /scripts/aggregations/cours_abandonnes.js
docker exec nosql_mongodb mongosh --quiet /scripts/recherche.js
docker exec nosql_mongodb mongosh --quiet /scripts/index.js

# 5. tests des fonctions Redis et de la synchronisation
python redis/test_partie2.py
python redis/test_synchronisation_mongodb.py

# 6. synchroniser les soumissions réussies, puis afficher les tops de 3 cours
python redis/synchronisation_mongodb.py

# on peut préciser les cours à afficher
python redis/synchronisation_mongodb.py --cours 1 2 3
```

Remarques :

- `synchronisation_mongodb.py` lit `soumissions` et `quiz` dans MongoDB sans modifier MongoDB. Il ajoute le score de chaque soumission réussie une seule fois dans `classement:<id_cours>` ; le suivi est stocké dans `synchronisation:soumissions:traitees`. Le script peut être relancé sans doubler les scores.
- Le test d'intégration vérifie les deux connexions, les apports par rapport aux soumissions MongoDB, et l'absence de double comptage à la deuxième synchronisation.
- Après une régénération des données MongoDB, réinitialisez ensemble les classements `classement:<id_cours>` et l'ensemble `synchronisation:soumissions:traitees` dans Redis. Sinon, les marqueurs empêcheraient de recalculer les scores depuis les nouvelles soumissions.
- `test_partie2.py` supprime `classement:1` pour préparer ses données : le lancer avant la synchronisation ou sur une base Redis isolée, jamais sur les classements réels déjà synchronisés.
- `MONGO_URI`, `REDIS_HOST` et `REDIS_PORT` configurent les connexions ; les scripts de synchronisation acceptent aussi `REDIS_DB`.
- Si `mongosh` est installé sur la machine, on peut aussi lancer `mongosh --quiet mongodb/recherche.js` directement.
- Sous Git Bash (Windows), il faut ajouter `MSYS_NO_PATHCONV=1` devant `docker exec`, sinon le chemin `/scripts/...` est modifié.
- Si les ports 27017 ou 6379 sont déjà pris par d'autres conteneurs, on peut changer les ports dans `docker-compose.yml` et indiquer la nouvelle adresse aux scripts Python avec `MONGO_URI` (par exemple `MONGO_URI=mongodb://localhost:27018`) et `REDIS_PORT` (par exemple `REDIS_PORT=6380`). C'est ce qui a été fait pour notre exécution, car d'autres conteneurs de TP occupaient déjà les ports par défaut.

## Ce que Mouad a fait (partie 1 : MongoDB)

- `docker-compose.yml` : MongoDB et Redis avec les ports par défaut.
- Modèle de données des 5 collections (`cours`, `quiz`, `apprenants`, `inscriptions`, `soumissions`), avec imbrication des modules dans les cours et références pour le reste.
- `mongodb/generer_donnees.py` : 100 cours, 395 quiz, 5 000 apprenants, 14 914 inscriptions et 39 786 soumissions, avec une graine fixe (`random.seed(42)`) et des insertions par paquets de 1 000 avec `insert_many`. Le script exporte aussi `data/ids_apprenants.txt` et `data/cours.json`.
- `mongodb/aggregations/taux_reussite_quiz.js` : taux de réussite par quiz (`$group`, `$lookup`).
- `mongodb/aggregations/temps_moyen_module.js` : temps moyen par module (`$unwind`, `$group`).
- `mongodb/aggregations/cours_abandonnes.js` : top 10 des cours les plus abandonnés (nombre et pourcentage).
- `mongodb/recherche.js` : index texte sur titre, description et tags, avec 3 exemples de recherche triés par pertinence.
- `mongodb/index.js` : index utiles aux agrégations et `explain("executionStats")` avant et après index sur deux requêtes.
- `resultats/` : sorties réelles de tous les scripts.
- `rapport.md` : sections 1, 2 et 3 rédigées.

## Travail réalisé pour la partie 2 : Redis

Les consignes initiales sont dans [`redis/LISEZ_MOI_PARTIE2.md`](redis/LISEZ_MOI_PARTIE2.md). La partie Redis comprend :

- chargement des cours depuis `data/cours.json` ;
- sessions avec durée de vie (`HSET`, `EXPIRE`, `TTL`) ;
- reprise de lecture (`reprise:<id_apprenant>:<id_cours>`) ;
- classement par cours avec des sorted sets (`ZADD`, `ZINCRBY`, `ZREVRANGE`, `ZREVRANK`, `ZSCORE`) ;
- compteurs de vues (`INCR`) ;
- synchronisation idempotente des soumissions MongoDB réussies vers les classements Redis ;
- 15 tests des fonctions Redis et 9 vérifications d'intégration ;
- résultats et analyse dans la section 4 du rapport.
- `redis/` : fonctions Redis, tests, consignes et synchronisation des soumissions MongoDB vers les classements Redis.

## Checklist finale

Partie 1 (Mouad)

- [x] `docker-compose.yml` avec MongoDB et Redis
- [x] Modèle de données et justification
- [x] Génération de 100 cours et 5 000 apprenants (avec inscriptions, quiz, soumissions)
- [x] Export `data/ids_apprenants.txt` et `data/cours.json`
- [x] Agrégation : taux de réussite par quiz
- [x] Agrégation : temps moyen par module
- [x] Agrégation : cours les plus abandonnés
- [x] Recherche plein texte
- [x] Index et `explain` avant / après
- [x] Rapport : sections 1 à 3

Partie 2 (Abdelaziz)

- [x] Chargement des données de départ dans Redis
- [x] Sessions avec `EXPIRE` / `TTL`
- [x] Reprise de lecture
- [x] Classement par cours (sorted sets)
- [x] Compteurs de vues
- [x] `test_partie2.py` : 15 OK
- [x] Synchronisation MongoDB–Redis et test d'idempotence
- [x] Rapport : section 4

Ensemble

- [x] Rapport : section 5 (conclusion et limites)
- [x] Relecture finale
