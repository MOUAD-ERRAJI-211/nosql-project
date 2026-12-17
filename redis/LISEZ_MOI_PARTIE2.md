# Partie 2 : Redis (réalisée par Abdelaziz)

La partie 1 (MongoDB) est terminée. Elle a produit deux fichiers dans `data/` :

- `data/ids_apprenants.txt` : les identifiants des 5 000 apprenants (de 1 à 5000), un par ligne ;
- `data/cours.json` : pour chacun des 100 cours, son identifiant, son titre et son nombre de modules.

La partie consiste à remplir les fonctions de `redis/redis_partie2.py`. La connexion à Redis et la lecture des deux fichiers étaient déjà écrites. Les fonctions Redis et l'intégration facultative MongoDB–Redis sont maintenant implémentées et vérifiées.

## Avant de commencer

1. Lancer les conteneurs depuis la racine du projet : `docker-compose up -d`
2. Installer les dépendances : `pip install -r requirements.txt`
3. Vérifier la connexion : `python redis/redis_partie2.py` doit afficher `Connexion à Redis : True`, 5000 apprenants et 100 cours.
4. Pour tester des commandes à la main : `docker exec -it nosql_redis redis-cli` (ou RedisInsight). Le mémo `redis/commandes_utiles.md` donne un exemple pour chaque commande.

Si le port 6379 est déjà pris sur ta machine (par un autre Redis), arrête l'autre conteneur, ou change le port dans `docker-compose.yml` et lance les scripts avec la variable `REDIS_PORT` (par exemple `REDIS_PORT=6380`).

## Noms des clés (déjà choisis, à respecter)

| Clé | Type Redis | Contenu | Exemple |
|---|---|---|---|
| `cours:<id_cours>` | hash | `titre`, `nb_modules` | `cours:1` -> titre "MongoDB : projets guidés", nb_modules 9 |
| `session:<id_apprenant>` | hash + durée de vie | `apprenant`, `debut` (date et heure de connexion) | `session:42` |
| `reprise:<id_apprenant>:<id_cours>` | hash | `module`, `minute` | `reprise:42:7` -> module 3, minute 12 |
| `classement:<id_cours>` | sorted set | membre = id de l'apprenant, score = points | `classement:7` |
| `vues:<id_cours>` | chaîne (compteur) | nombre de vues | `vues:7` -> "153" |

Les identifiants sont les mêmes que dans MongoDB (`cours._id` et `apprenants._id` sont des entiers).

## Tâches, dans l'ordre

- [x] **0. Données de départ** : compléter `charger_donnees_depart()`. Pour chaque cours de `data/cours.json`, créer le hash `cours:<id>` (`HSET`) et mettre `vues:<id>` à 0 (`SET`).
- [x] **1. Sessions** : compléter `creer_session()` et `lire_session()`.
  - À la connexion d'un apprenant, créer le hash `session:<id>` (`HSET`) puis lui donner une durée de vie avec `EXPIRE` (1800 secondes par défaut).
  - Relire la session avec `HGETALL` et le temps restant avec `TTL`. Quand la clé a expiré, `HGETALL` renvoie un dictionnaire vide et `TTL` renvoie -2.
- [x] **2. Reprise de lecture** : compléter `enregistrer_reprise()` et `lire_reprise()`.
  - Enregistrer le module et la minute où l'apprenant s'est arrêté dans un cours : `HSET reprise:<id_apprenant>:<id_cours> module 3 minute 12`.
  - Relire avec `HGETALL`. Un nouvel `HSET` remplace les anciennes valeurs.
- [x] **3. Classement par cours** : compléter `ajouter_points()`, `top10()` et `rang_apprenant()`.
  - Un sorted set par cours : `classement:<id_cours>`.
  - Mise à jour : `ZINCRBY` pour ajouter des points (ou `ZADD` pour fixer un score).
  - Top 10 : `ZREVRANGE classement:<id_cours> 0 9 WITHSCORES`.
  - Rang d'un apprenant : `ZREVRANK` (attention : le premier a le rang 0, il faut ajouter 1) et son score avec `ZSCORE`.
- [x] **4. Compteurs de vues** : compléter `ajouter_vue()` (`INCR vues:<id_cours>`) et `lire_vues()` (`GET`, puis conversion en entier).
- [x] **5. Vérifier** : `python redis/test_partie2.py` affiche `15 OK, 0 erreur(s)`.
- [x] **6. Rapport** : rédiger la section 4 « Partie Redis » de `rapport.md`, avec les sorties réelles des tests et vérifications Redis CLI.
- [x] **7. README** : cocher les tâches terminées dans la checklist finale du `README.md`.

## Intégration facultative réalisée

Le script `redis/synchronisation_mongodb.py` lit les soumissions réussies dans MongoDB, retrouve le cours via le quiz et ajoute les scores au sorted set Redis `classement:<id_cours>` avec `ZINCRBY`. Il ne modifie pas MongoDB. Un script Lua utilise `SADD` sur `synchronisation:soumissions:traitees`, puis incrémente le classement seulement si l'identifiant de soumission vient d'être ajouté ; les deux opérations sont atomiques. Le test `redis/test_synchronisation_mongodb.py` valide les connexions, les scores, l'exclusion des soumissions échouées et l'absence de double comptage lors d'une seconde synchronisation.

- [x] **8. Synchronisation MongoDB–Redis** : ajout idempotent et test d'intégration (9 vérifications).

## Remarques sur les commandes

- Les hash (`HSET`, `HGET`, `HGETALL`) servent aux sessions, à la reprise et aux cours. Le cahier des charges autorise les hash, mais si une de ces commandes n'a pas été vue en cours, il faut le dire en une phrase dans le rapport.
- `test_partie2.py` utilise aussi `DEL` (pour vider les clés de test avant de recommencer) et `PING` (pour tester la connexion).
- Attention : `test_partie2.py` supprime `classement:1`. Lance-le avant la synchronisation sur une base Redis de test ; ne le relance pas sur les classements réels.
- En Python (bibliothèque `redis`), les commandes ont le même nom en minuscules : `r.hset(...)`, `r.expire(...)`, `r.zincrby(...)`, `r.zrevrange(..., withscores=True)`, etc.
