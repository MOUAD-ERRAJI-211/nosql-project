# Mémo des commandes Redis pour la partie 2

À tester dans `redis-cli` (`docker exec -it nosql_redis redis-cli`) ou dans RedisInsight.
Pour chaque commande : l'exemple dans `redis-cli`, puis l'équivalent en Python avec la bibliothèque `redis` (`r` est la connexion créée dans `redis_partie2.py`).

## Connexion et clés

| Commande | Rôle | Exemple redis-cli | Python |
|---|---|---|---|
| `PING` | tester la connexion | `PING` -> `PONG` | `r.ping()` |
| `KEYS` | lister des clés (à éviter sur une grosse base) | `KEYS classement:*` | `r.keys("classement:*")` |
| `DEL` | supprimer une clé | `DEL reprise:1:1` | `r.delete("reprise:1:1")` |
| `EXISTS` | savoir si une clé existe | `EXISTS session:1` -> 1 ou 0 | `r.exists("session:1")` |

## Chaînes et compteurs (vues)

| Commande | Rôle | Exemple redis-cli | Python |
|---|---|---|---|
| `SET` | écrire une valeur | `SET vues:7 0` | `r.set("vues:7", 0)` |
| `GET` | lire une valeur | `GET vues:7` -> `"0"` | `r.get("vues:7")` |
| `INCR` | ajouter 1 (crée la clé à 0 si elle n'existe pas) | `INCR vues:7` -> `1` | `r.incr("vues:7")` |

## Hash (cours, sessions, reprise de lecture)

| Commande | Rôle | Exemple redis-cli | Python |
|---|---|---|---|
| `HSET` | écrire un ou plusieurs champs | `HSET reprise:42:7 module 3 minute 12` | `r.hset("reprise:42:7", mapping={"module": 3, "minute": 12})` |
| `HGET` | lire un champ | `HGET reprise:42:7 module` -> `"3"` | `r.hget("reprise:42:7", "module")` |
| `HGETALL` | lire tous les champs | `HGETALL reprise:42:7` | `r.hgetall("reprise:42:7")` -> `{"module": "3", "minute": "12"}` |

## Durée de vie (sessions)

| Commande | Rôle | Exemple redis-cli | Python |
|---|---|---|---|
| `EXPIRE` | supprimer la clé après N secondes | `EXPIRE session:42 1800` | `r.expire("session:42", 1800)` |
| `TTL` | secondes restantes (-1 : pas de durée, -2 : clé absente) | `TTL session:42` -> `1795` | `r.ttl("session:42")` |

Exemple complet d'une session :

```
HSET session:42 apprenant 42 debut "2026-12-13 10:00"
EXPIRE session:42 1800
TTL session:42
HGETALL session:42
```

## Sorted sets (classement par cours)

| Commande | Rôle | Exemple redis-cli | Python |
|---|---|---|---|
| `ZADD` | ajouter un membre avec un score (ou remplacer le score) | `ZADD classement:7 80 42` | `r.zadd("classement:7", {42: 80})` |
| `ZINCRBY` | ajouter des points à un membre | `ZINCRBY classement:7 15 42` -> `"95"` | `r.zincrby("classement:7", 15, 42)` |
| `ZREVRANGE` | membres du plus grand score au plus petit | `ZREVRANGE classement:7 0 9 WITHSCORES` | `r.zrevrange("classement:7", 0, 9, withscores=True)` |
| `ZREVRANK` | rang d'un membre (0 = premier) | `ZREVRANK classement:7 42` -> `0` | `r.zrevrank("classement:7", 42)` |
| `ZSCORE` | score d'un membre | `ZSCORE classement:7 42` -> `"95"` | `r.zscore("classement:7", 42)` |

Exemple complet d'un classement :

```
ZADD classement:7 50 1
ZADD classement:7 80 2
ZINCRBY classement:7 40 1
ZREVRANGE classement:7 0 9 WITHSCORES
ZREVRANK classement:7 1
ZSCORE classement:7 1
```

Résultat attendu : l'apprenant 1 a 90 points, il est premier (rang 0), l'apprenant 2 est deuxième avec 80 points.
