# Vérification de la partie 2 (Redis)
#
# Appelle les fonctions de redis_partie2.py avec des valeurs connues
# et compare avec ce qu'on doit obtenir. Pour chaque test on affiche
# OK ou ERREUR, avec la valeur obtenue et la valeur attendue.
#
# Lancement (depuis la racine du projet) : python redis/test_partie2.py
# Prérequis : Redis lancé (docker-compose up -d) et data/ rempli par la partie 1.

import redis_partie2 as rp

nb_ok = 0
nb_erreurs = 0


def verifier(nom, obtenu, attendu):
    global nb_ok, nb_erreurs
    if obtenu == attendu:
        nb_ok += 1
        print(f"[OK]     {nom} : {obtenu}")
    else:
        nb_erreurs += 1
        print(f"[ERREUR] {nom}\n         obtenu  : {obtenu}\n         attendu : {attendu}")


print("Connexion à Redis :", rp.r.ping())

# on supprime les clés utilisées par le test pour pouvoir le relancer
rp.r.delete("session:1", "reprise:1:1", "reprise:2:1", "classement:1")

# ---------------------------------------------------------------
print("\n--- 0. Chargement des données de départ ---")
cours = rp.lire_cours()
verifier("nombre de cours chargés", rp.charger_donnees_depart(), len(cours))
verifier("titre dans le hash cours:1", rp.r.hget("cours:1", "titre"), cours[0]["titre"])
verifier("nb_modules dans le hash cours:1", rp.r.hget("cours:1", "nb_modules"), str(cours[0]["nb_modules"]))
verifier("compteur vues:1 après chargement", rp.r.get("vues:1"), "0")

# ---------------------------------------------------------------
print("\n--- 1. Sessions ---")
rp.creer_session(1, 60)
resultat = rp.lire_session(1)
if resultat is None:
    verifier("lire_session(1)", None, "un couple (session, ttl)")
else:
    session, ttl = resultat
    verifier("la session de l'apprenant 1 existe", len(session) > 0, True)
    verifier("TTL entre 1 et 60 secondes", 0 < ttl <= 60, True)
    print("         contenu de la session :", session, "| TTL :", ttl)
verifier("lire_session d'un apprenant non connecté", rp.lire_session(2), ({}, -2))

# ---------------------------------------------------------------
print("\n--- 2. Reprise de lecture ---")
rp.enregistrer_reprise(1, 1, 3, 12)
verifier("reprise apprenant 1, cours 1", rp.lire_reprise(1, 1), {"module": "3", "minute": "12"})
rp.enregistrer_reprise(1, 1, 4, 5)  # l'apprenant a avancé
verifier("reprise après avoir avancé", rp.lire_reprise(1, 1), {"module": "4", "minute": "5"})
verifier("reprise d'un cours jamais commencé", rp.lire_reprise(2, 1), {})

# ---------------------------------------------------------------
print("\n--- 3. Classement du cours 1 ---")
# l'apprenant i reçoit i * 10 points (1 -> 10, 2 -> 20, ..., 12 -> 120)
for id_apprenant in range(1, 13):
    rp.ajouter_points(1, id_apprenant, id_apprenant * 10)
# l'apprenant 3 réussit un quiz et gagne encore 100 points : 30 + 100 = 130
verifier("nouveau score de l'apprenant 3", rp.ajouter_points(1, 3, 100), 130.0)

top = rp.top10(1)
if top is not None:
    # redis-py renvoie les identifiants en chaînes : on les convertit pour comparer
    top = [(int(a), float(s)) for a, s in top]
attendu = [(3, 130.0), (12, 120.0), (11, 110.0), (10, 100.0), (9, 90.0),
           (8, 80.0), (7, 70.0), (6, 60.0), (5, 50.0), (4, 40.0)]
verifier("top 10 du cours 1", top, attendu)
verifier("rang et score de l'apprenant 12", rp.rang_apprenant(1, 12), (2, 120.0))
verifier("rang d'un apprenant absent du classement", rp.rang_apprenant(1, 4999), (None, None))

# ---------------------------------------------------------------
print("\n--- 4. Compteur de vues du cours 1 ---")
for _ in range(5):
    rp.ajouter_vue(1)
verifier("vues du cours 1 après 5 vues", rp.lire_vues(1), 5)

# ---------------------------------------------------------------
print(f"\nRésultat : {nb_ok} OK, {nb_erreurs} erreur(s)")
