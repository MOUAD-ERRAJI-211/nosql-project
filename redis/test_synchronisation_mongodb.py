"""Tests d'integration de la synchronisation MongoDB-Redis.

Lancement depuis la racine du projet :
    python redis/test_synchronisation_mongodb.py

Le test conserve les donnees Redis existantes et verifie que chaque nouvelle
soumission contribue une fois, puis que la seconde synchronisation ne change
plus aucun score.
"""

import math

import redis
from pymongo import MongoClient

from synchronisation_mongodb import (
    CLE_SOUMISSIONS_TRAITEES,
    MONGO_URI,
    NOM_BASE,
    REDIS_DB,
    REDIS_HOST,
    REDIS_PORT,
    synchroniser,
)


def calculer_scores_attendus(db):
    """Agrege les scores reussis en retrouvant le cours via le quiz."""
    pipeline = [
        {"$match": {"reussi": True}},
        {
            "$lookup": {
                "from": "quiz",
                "localField": "quiz",
                "foreignField": "_id",
                "as": "quiz_doc",
            }
        },
        {"$unwind": "$quiz_doc"},
        {
            "$group": {
                "_id": {
                    "cours": "$quiz_doc.cours",
                    "apprenant": "$apprenant",
                },
                "score": {"$sum": "$score"},
            }
        },
    ]
    return {
        (str(doc["_id"]["cours"]), str(doc["_id"]["apprenant"])): doc["score"]
        for doc in db.soumissions.aggregate(pipeline)
    }


def lire_classements(client_redis, cours):
    classements = {}
    for id_cours in cours:
        membres = client_redis.zrange(
            f"classement:{id_cours}", 0, -1, withscores=True
        )
        for id_apprenant, score in membres:
            classements[(str(id_cours), id_apprenant)] = score
    return classements


def verifier(condition, message):
    if not condition:
        raise AssertionError(message)
    print(f"[OK] {message}")


def main():
    client_mongo = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
    client_redis = redis.Redis(
        host=REDIS_HOST,
        port=REDIS_PORT,
        db=REDIS_DB,
        decode_responses=True,
        socket_connect_timeout=5,
    )
    try:
        verifier(client_mongo.admin.command("ping")["ok"] == 1.0, "connexion MongoDB")
        verifier(client_redis.ping(), "connexion Redis")
        db = client_mongo[NOM_BASE]
        scores_attendus = calculer_scores_attendus(db)
        cours = sorted({id_cours for id_cours, _ in scores_attendus}, key=int)

        marqueurs_avant = client_redis.smembers(CLE_SOUMISSIONS_TRAITEES)
        scores_avant = lire_classements(client_redis, cours)
        resultats = synchroniser(db, client_redis)

        contributions_nouvelles = {}
        identifiants_reussis = set()
        soumissions_non_marquees = db.soumissions.find(
            {"reussi": True},
            {"_id": 1, "apprenant": 1, "quiz": 1, "score": 1},
        )
        cours_par_quiz = {
            quiz["_id"]: quiz["cours"]
            for quiz in db.quiz.find({}, {"_id": 1, "cours": 1})
        }
        for soumission in soumissions_non_marquees:
            identifiant = str(soumission["_id"])
            identifiants_reussis.add(identifiant)
            if identifiant in marqueurs_avant:
                continue
            cle = (
                str(cours_par_quiz[soumission["quiz"]]),
                str(soumission["apprenant"]),
            )
            contributions_nouvelles[cle] = (
                contributions_nouvelles.get(cle, 0) + soumission["score"]
            )

        scores_apres = lire_classements(client_redis, cours)
        scores_incrementaux_corrects = all(
            math.isclose(
                scores_apres.get(cle, 0.0),
                scores_avant.get(cle, 0.0) + contributions_nouvelles.get(cle, 0),
                rel_tol=0,
                abs_tol=1e-9,
            )
            for cle in set(scores_avant) | set(contributions_nouvelles)
        )
        verifier(
            scores_incrementaux_corrects,
            "les scores Redis correspondent aux nouveaux apports MongoDB",
        )
        verifier(
            identifiants_reussis.issubset(
                client_redis.smembers(CLE_SOUMISSIONS_TRAITEES)
            ),
            "chaque soumission réussie est marquée comme traitée",
        )
        identifiants_echoues = {
            str(doc["_id"])
            for doc in db.soumissions.find(
                {"reussi": False},
                {"_id": 1},
            )
        }
        verifier(
            identifiants_echoues.isdisjoint(
                client_redis.smembers(CLE_SOUMISSIONS_TRAITEES)
            ),
            "les soumissions échouées restent exclues",
        )
        verifier(
            all(
                cle in scores_apres and scores_apres[cle] >= score
                for cle, score in scores_attendus.items()
            ),
            "les scores Redis couvrent les totaux agrégés depuis MongoDB",
        )
        verifier(
            resultats["soumissions_reussies"]
            == db.soumissions.count_documents({"reussi": True}),
            "toutes les soumissions réussies ont été examinées",
        )

        scores_seconde_synchro = lire_classements(client_redis, cours)
        resultats_seconde_synchro = synchroniser(db, client_redis)
        scores_apres_seconde = lire_classements(client_redis, cours)
        verifier(
            scores_apres_seconde == scores_seconde_synchro,
            "la deuxième synchronisation ne double aucun score",
        )
        verifier(
            resultats_seconde_synchro["soumissions_ajoutees"] == 0,
            "aucune soumission n'est ajoutée à nouveau",
        )

        nombre_marqueurs = client_redis.scard(CLE_SOUMISSIONS_TRAITEES)
        print(
            f"Soumissions réussies : {resultats['soumissions_reussies']}; "
            f"ajoutées au premier passage : {resultats['soumissions_ajoutees']}; "
            f"marqueurs Redis : {nombre_marqueurs}"
        )
    finally:
        client_mongo.close()
        client_redis.close()


if __name__ == "__main__":
    main()
