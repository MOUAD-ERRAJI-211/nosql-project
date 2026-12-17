"""Synchronise les soumissions reussies de MongoDB vers les classements Redis.

Lancement depuis la racine du projet :
    python redis/synchronisation_mongodb.py
    python redis/synchronisation_mongodb.py --cours 1 2 3

Chaque soumission MongoDB n'est appliquee qu'une seule fois. L'identifiant de
la soumission et l'increment du sorted set sont traites dans le meme script Lua.
"""

import argparse
import math
import os
from numbers import Real

import redis
from pymongo import MongoClient

MONGO_URI = os.environ.get("MONGO_URI", "mongodb://localhost:27017")
NOM_BASE = "plateforme_formation"
REDIS_HOST = os.environ.get("REDIS_HOST", "localhost")
REDIS_PORT = int(os.environ.get("REDIS_PORT", "6379"))
REDIS_DB = int(os.environ.get("REDIS_DB", "0"))
CLE_SOUMISSIONS_TRAITEES = "synchronisation:soumissions:traitees"
TAILLE_PAQUET = 500

APPLIQUER_SOUMISSION = """
if redis.call("SADD", KEYS[2], ARGV[1]) == 1 then
    redis.call("ZINCRBY", KEYS[1], ARGV[2], ARGV[3])
    return 1
end
return 0
"""


def charger_cours_par_quiz(db):
    """Construit la correspondance quiz -> cours depuis la collection quiz."""
    return {
        quiz["_id"]: quiz["cours"]
        for quiz in db.quiz.find({}, {"_id": 1, "cours": 1})
    }


def synchroniser(db, client_redis):
    """Applique chaque soumission reussie une fois et renvoie un bilan."""
    cours_par_quiz = charger_cours_par_quiz(db)
    appliquer = client_redis.register_script(APPLIQUER_SOUMISSION)
    pipeline = client_redis.pipeline()
    nb_en_attente = 0
    nb_soumissions = 0
    nb_ajoutees = 0
    soumissions_par_cours = {}

    def executer_paquet():
        nonlocal nb_en_attente, nb_ajoutees
        if not nb_en_attente:
            return
        nb_ajoutees += sum(pipeline.execute())
        nb_en_attente = 0

    soumissions = db.soumissions.find(
        {"reussi": True},
        {"_id": 1, "apprenant": 1, "quiz": 1, "score": 1},
    )
    for soumission in soumissions:
        champs_requis = ("_id", "apprenant", "quiz", "score")
        manquants = [champ for champ in champs_requis if champ not in soumission]
        if manquants:
            raise ValueError(
                f"Soumission {soumission.get('_id')} sans champ(s) requis : "
                f"{', '.join(manquants)}"
            )
        id_quiz = soumission["quiz"]
        if id_quiz not in cours_par_quiz:
            raise ValueError(
                f"Le quiz {id_quiz} de la soumission {soumission['_id']} "
                "n'existe pas dans la collection quiz"
            )

        score = soumission["score"]
        if isinstance(score, bool) or not isinstance(score, Real) or not math.isfinite(score):
            raise ValueError(
                f"Score invalide pour la soumission {soumission['_id']} : {score!r}"
            )

        id_cours = cours_par_quiz[id_quiz]
        appliquer(
            keys=[
                f"classement:{id_cours}",
                CLE_SOUMISSIONS_TRAITEES,
            ],
            args=[
                str(soumission["_id"]),
                str(score),
                str(soumission["apprenant"]),
            ],
            client=pipeline,
        )
        nb_en_attente += 1
        nb_soumissions += 1
        soumissions_par_cours[id_cours] = soumissions_par_cours.get(id_cours, 0) + 1
        if nb_en_attente >= TAILLE_PAQUET:
            executer_paquet()
    executer_paquet()

    return {
        "soumissions_reussies": nb_soumissions,
        "soumissions_ajoutees": nb_ajoutees,
        "soumissions_deja_traitees": nb_soumissions - nb_ajoutees,
        "soumissions_par_cours": soumissions_par_cours,
    }


def afficher_top10(client_redis, cours, nombre=10):
    """Affiche les meilleurs apprenants de chaque cours demande."""
    for id_cours in cours:
        classement = client_redis.zrevrange(
            f"classement:{id_cours}", 0, nombre - 1, withscores=True
        )
        print(f"\nTop {nombre} du cours {id_cours} :")
        if not classement:
            print("  aucun apprenant classe")
            continue
        for rang, (id_apprenant, score) in enumerate(classement, start=1):
            print(f"  {rang:2}. apprenant {id_apprenant} - {score:g} points")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--cours",
        nargs="+",
        type=int,
        help="identifiants des cours dont afficher le top 10",
    )
    args = parser.parse_args()

    client_mongo = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
    client_redis = redis.Redis(
        host=REDIS_HOST,
        port=REDIS_PORT,
        db=REDIS_DB,
        decode_responses=True,
        socket_connect_timeout=5,
    )
    try:
        print("Connexion à MongoDB :", client_mongo.admin.command("ping")["ok"] == 1.0)
        print("Connexion à Redis :", client_redis.ping())
        bilan = synchroniser(client_mongo[NOM_BASE], client_redis)
        print(
            "Soumissions réussies : {soumissions_reussies}, ajoutées : "
            "{soumissions_ajoutees}, déjà traitées : {soumissions_deja_traitees}"
            .format(**bilan)
        )

        if args.cours:
            cours_a_afficher = args.cours
        else:
            cours_a_afficher = [
                id_cours
                for id_cours, _ in sorted(
                    bilan["soumissions_par_cours"].items(),
                    key=lambda item: (-item[1], item[0]),
                )[:3]
            ]
        if cours_a_afficher:
            afficher_top10(client_redis, cours_a_afficher)
        else:
            print("Aucune soumission réussie à classer.")
    finally:
        client_mongo.close()
        client_redis.close()


if __name__ == "__main__":
    main()
