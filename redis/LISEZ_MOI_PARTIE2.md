# Partie 2 : Redis (à faire par Abdelaziz)

La partie 1 (MongoDB) est terminée. Elle a produit deux fichiers dans `data/` :

- `data/ids_apprenants.txt` : les identifiants des 5 000 apprenants (de 1 à 5000), un par ligne ;
- `data/cours.json` : pour chacun des 100 cours, son identifiant, son titre et son nombre de modules.

Ta partie consiste à remplir les fonctions de `redis/redis_partie2.py`. La connexion à Redis et la lecture des deux fichiers sont déjà écrites. Chaque fonction contient un commentaire qui dit quoi faire et quelle commande utiliser, et un `# TODO (Abdelaziz)` à remplacer par ton code.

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

- [ ] **0. Données de départ** : compléter `charger_donnees_depart()`. Pour chaque cours de `data/cours.json`, créer le hash `cours:<id>` (`HSET`) et mettre `vues:<id>` à 0 (`SET`).
- [ ] **1. Sessions** : compléter `creer_session()` et `lire_session()`.
  - À la connexion d'un apprenant, créer le hash `session:<id>` (`HSET`) puis lui donner une durée de vie avec `EXPIRE` (1800 secondes par défaut).
  - Relire la session avec `HGETALL` et le temps restant avec `TTL`. Quand la clé a expiré, `HGETALL` renvoie un dictionnaire vide et `TTL` renvoie -2.
- [ ] **2. Reprise de lecture** : compléter `enregistrer_reprise()` et `lire_reprise()`.
  - Enregistrer le module et la minute où l'apprenant s'est arrêté dans un cours : `HSET reprise:<id_apprenant>:<id_cours> module 3 minute 12`.
  - Relire avec `HGETALL`. Un nouvel `HSET` remplace les anciennes valeurs.
- [ ] **3. Classement par cours** : compléter `ajouter_points()`, `top10()` et `rang_apprenant()`.
  - Un sorted set par cours : `classement:<id_cours>`.
  - Mise à jour : `ZINCRBY` pour ajouter des points (ou `ZADD` pour fixer un score).
  - Top 10 : `ZREVRANGE classement:<id_cours> 0 9 WITHSCORES`.
  - Rang d'un apprenant : `ZREVRANK` (attention : le premier a le rang 0, il faut ajouter 1) et son score avec `ZSCORE`.
- [ ] **4. Compteurs de vues** : compléter `ajouter_vue()` (`INCR vues:<id_cours>`) et `lire_vues()` (`GET`, puis conversion en entier).
- [ ] **5. Vérifier** : lancer `python redis/test_partie2.py` depuis la racine du projet. Le script doit afficher `15 OK, 0 erreur(s)`. Chaque ligne `[ERREUR]` montre la valeur obtenue et la valeur attendue.
- [ ] **6. Rapport** : rédiger la section 4 « Partie Redis » de `rapport.md` (sessions, reprise de lecture, classement, compteurs de vues), avec les vraies sorties de `test_partie2.py` et quelques commandes tapées dans `redis-cli`.
- [ ] **7. README** : cocher tes cases dans la checklist finale du `README.md`.

## Idée facultative

Pour avoir des classements plus réalistes, tu peux remplir `classement:<id_cours>` à partir de la collection `soumissions` de MongoDB (par exemple ajouter le score de chaque soumission réussie avec `ZINCRBY`). Ce n'est pas obligatoire.

## Remarques sur les commandes

- Les hash (`HSET`, `HGET`, `HGETALL`) servent aux sessions, à la reprise et aux cours. Le cahier des charges autorise les hash, mais si une de ces commandes n'a pas été vue en cours, il faut le dire en une phrase dans le rapport.
- `test_partie2.py` utilise aussi `DEL` (pour vider les clés de test avant de recommencer) et `PING` (pour tester la connexion).
- En Python (bibliothèque `redis`), les commandes ont le même nom en minuscules : `r.hset(...)`, `r.expire(...)`, `r.zincrby(...)`, `r.zrevrange(..., withscores=True)`, etc.
