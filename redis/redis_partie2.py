# Partie 2 : Redis (à compléter par Abdelaziz)
#
# Ce fichier est un squelette. La connexion est déjà écrite.
# Chaque fonction dit ce qu'elle doit faire et quelle commande Redis utiliser.
# Remplace chaque "# TODO (Abdelaziz)" par le code, puis lance test_partie2.py.
#
# Noms de clés à utiliser (voir LISEZ_MOI_PARTIE2.md) :
#   session:<id_apprenant>                 hash   + EXPIRE
#   reprise:<id_apprenant>:<id_cours>      hash   (module, minute)
#   classement:<id_cours>                  sorted set (membre = id_apprenant, score = points)
#   vues:<id_cours>                        chaîne utilisée comme compteur (INCR)
#   cours:<id_cours>                       hash   (titre, nb_modules)
#
# Par défaut on se connecte à localhost:6379.
# On peut changer avec les variables d'environnement REDIS_HOST et REDIS_PORT.

import os
import json
from datetime import datetime

import redis

REDIS_HOST = os.environ.get("REDIS_HOST", "localhost")
REDIS_PORT = int(os.environ.get("REDIS_PORT", "6379"))

# decode_responses=True : Redis renvoie des chaînes Python au lieu d'octets
r = redis.Redis(host=REDIS_HOST, port=REDIS_PORT, decode_responses=True)

# dossier data/ produit par la partie 1 (generer_donnees.py)
DOSSIER_DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")


# ---------------------------------------------------------------
# 0. Chargement des données de départ
# ---------------------------------------------------------------

def lire_ids_apprenants():
    """Renvoie la liste des identifiants d'apprenants (entiers) lus dans
    data/ids_apprenants.txt. Déjà écrite."""
    with open(os.path.join(DOSSIER_DATA, "ids_apprenants.txt"), encoding="utf-8") as f:
        return [int(ligne) for ligne in f if ligne.strip()]


def lire_cours():
    """Renvoie la liste des cours lus dans data/cours.json :
    [{"id": 1, "titre": "...", "nb_modules": 9}, ...]. Déjà écrite."""
    with open(os.path.join(DOSSIER_DATA, "cours.json"), encoding="utf-8") as f:
        return json.load(f)


def charger_donnees_depart():
    """Pour chaque cours de data/cours.json :
      - créer le hash cours:<id> avec les champs titre et nb_modules
        (commande HSET cours:<id> titre "..." nb_modules 9) ;
      - mettre le compteur vues:<id> à 0 (commande SET vues:<id> 0).
    Renvoie le nombre de cours chargés."""
    cours = lire_cours()
    for cours_item in cours:
        id_cours = cours_item["id"]
        r.hset(
            f"cours:{id_cours}",
            mapping={
                "titre": cours_item["titre"],
                "nb_modules": cours_item["nb_modules"],
            },
        )
        r.set(f"vues:{id_cours}", 0)
    return len(cours)


# ---------------------------------------------------------------
# 1. Sessions
# ---------------------------------------------------------------

def creer_session(id_apprenant, duree_secondes=1800):
    """Crée la session d'un apprenant qui se connecte.
      - HSET session:<id_apprenant> apprenant <id> debut <date et heure>
      - EXPIRE session:<id_apprenant> <duree_secondes>
    (30 minutes par défaut). Après ce délai, Redis supprime la clé tout seul."""
    cle = f"session:{id_apprenant}"
    r.hset(
        cle,
        mapping={
            "apprenant": id_apprenant,
            "debut": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        },
    )
    r.expire(cle, duree_secondes)


def lire_session(id_apprenant):
    """Renvoie un couple (contenu de la session, temps restant en secondes).
      - HGETALL session:<id_apprenant>  -> dictionnaire (vide si la session a expiré)
      - TTL session:<id_apprenant>      -> secondes restantes (-2 si la clé n'existe plus)"""
    cle = f"session:{id_apprenant}"
    return r.hgetall(cle), r.ttl(cle)


# ---------------------------------------------------------------
# 2. Reprise de lecture
# ---------------------------------------------------------------

def enregistrer_reprise(id_apprenant, id_cours, module, minute):
    """Mémorise où l'apprenant s'est arrêté dans un cours.
      - HSET reprise:<id_apprenant>:<id_cours> module <module> minute <minute>
    Si l'apprenant avance, on rappelle la fonction : les valeurs sont remplacées."""
    r.hset(
        f"reprise:{id_apprenant}:{id_cours}",
        mapping={"module": module, "minute": minute},
    )


def lire_reprise(id_apprenant, id_cours):
    """Renvoie le point de reprise sous forme de dictionnaire,
    par exemple {"module": "3", "minute": "12"}.
      - HGETALL reprise:<id_apprenant>:<id_cours>
    Renvoie un dictionnaire vide si l'apprenant n'a jamais commencé le cours."""
    return r.hgetall(f"reprise:{id_apprenant}:{id_cours}")


# ---------------------------------------------------------------
# 3. Classement par cours (sorted sets)
# ---------------------------------------------------------------

def ajouter_points(id_cours, id_apprenant, points):
    """Ajoute des points à un apprenant dans le classement d'un cours
    (par exemple après un quiz réussi).
      - ZINCRBY classement:<id_cours> <points> <id_apprenant>
    (si l'apprenant n'est pas encore dans le classement, il est ajouté).
    Pour fixer directement un score, on utiliserait ZADD classement:<id_cours> <score> <id_apprenant>.
    Renvoie le nouveau score."""
    return r.zincrby(
        f"classement:{id_cours}", points, str(id_apprenant)
    )


def top10(id_cours):
    """Renvoie les 10 meilleurs apprenants d'un cours, du meilleur au moins bon,
    sous forme de liste de couples (id_apprenant, score).
      - ZREVRANGE classement:<id_cours> 0 9 WITHSCORES"""
    return r.zrevrange(f"classement:{id_cours}", 0, 9, withscores=True)


def rang_apprenant(id_cours, id_apprenant):
    """Renvoie un couple (rang, score) pour un apprenant dans un cours.
      - ZREVRANK classement:<id_cours> <id_apprenant> -> 0 pour le premier, donc ajouter 1
      - ZSCORE   classement:<id_cours> <id_apprenant> -> score
    Renvoie (None, None) si l'apprenant n'est pas dans le classement."""
    cle = f"classement:{id_cours}"
    rang = r.zrevrank(cle, str(id_apprenant))
    if rang is None:
        return None, None
    score = r.zscore(cle, str(id_apprenant))
    return rang + 1, score


# ---------------------------------------------------------------
# 4. Compteurs de vues
# ---------------------------------------------------------------

def ajouter_vue(id_cours):
    """Compte une vue de plus pour un cours.
      - INCR vues:<id_cours>
    Renvoie la nouvelle valeur du compteur."""
    return r.incr(f"vues:{id_cours}")


def lire_vues(id_cours):
    """Renvoie le nombre de vues d'un cours (entier).
      - GET vues:<id_cours>  (la valeur est une chaîne, la convertir avec int)"""
    return int(r.get(f"vues:{id_cours}"))


if __name__ == "__main__":
    # petit test de connexion
    print("Connexion à Redis :", r.ping())
    print("Nombre d'apprenants dans data/ :", len(lire_ids_apprenants()))
    print("Nombre de cours dans data/ :", len(lire_cours()))
