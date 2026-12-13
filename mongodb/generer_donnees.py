# Génération des données de la plateforme de formation (partie MongoDB)
#
# Crée dans la base "plateforme_formation" :
#   - 100 cours (avec modules imbriqués, vidéos et exercices)
#   - les quiz rattachés aux modules
#   - 5 000 apprenants
#   - les inscriptions (environ 3 par apprenant) avec les modules suivis
#   - les soumissions de quiz
# puis exporte dans data/ les fichiers utiles pour la partie Redis.
#
# Lancement : python mongodb/generer_donnees.py
# Par défaut on se connecte à mongodb://localhost:27017.
# On peut changer l'adresse avec la variable d'environnement MONGO_URI.

import os
import json
import random
from datetime import datetime, timedelta

from pymongo import MongoClient

# graine fixe : on obtient toujours les mêmes données
random.seed(42)

MONGO_URI = os.environ.get("MONGO_URI", "mongodb://localhost:27017")
NOM_BASE = "plateforme_formation"

NB_COURS = 100
NB_APPRENANTS = 5000
TAILLE_PAQUET = 1000  # nombre de documents envoyés par insert_many

# dossier data/ à la racine du projet (pour la partie 2)
DOSSIER_DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")


# ---------------------------------------------------------------
# Petites listes pour fabriquer les noms et les titres
# ---------------------------------------------------------------

# sujet -> catégorie
SUJETS = {
    "Python": "Programmation",
    "Java": "Programmation",
    "Algorithmique": "Programmation",
    "Développement web": "Programmation",
    "Git et GitHub": "Programmation",
    "Bases de données SQL": "Données",
    "MongoDB": "Données",
    "Analyse de données": "Données",
    "Visualisation de données": "Données",
    "Big Data avec Spark": "Données",
    "Apprentissage automatique": "Intelligence artificielle",
    "Deep learning": "Intelligence artificielle",
    "Traitement du langage naturel": "Intelligence artificielle",
    "Vision par ordinateur": "Intelligence artificielle",
    "Statistiques": "Mathématiques",
    "Probabilités": "Mathématiques",
    "Algèbre linéaire": "Mathématiques",
    "Réseaux informatiques": "Systèmes et réseaux",
    "Sécurité des systèmes": "Systèmes et réseaux",
    "Linux": "Systèmes et réseaux",
    "Docker et conteneurs": "Systèmes et réseaux",
    "Cloud computing": "Systèmes et réseaux",
    "Gestion de projet agile": "Management",
    "Communication professionnelle": "Management",
    "Excel avancé": "Bureautique",
}

# le titre d'un cours = sujet + suffixe, par exemple "Python : les bases"
SUFFIXES = ["les bases", "mise en pratique", "cours complet", "projets guidés", "niveau avancé"]

NIVEAUX = ["debutant", "intermediaire", "avance"]

MOTS_TAGS = ["pratique", "projet", "théorie", "examen", "certification",
             "exercices corrigés", "vidéo", "débutant", "avancé", "carrière"]

TITRES_MODULES = ["Présentation générale", "Notions de base", "Premiers exemples",
                  "Concepts importants", "Mise en pratique", "Cas d'étude",
                  "Approfondissement", "Outils et environnement", "Erreurs fréquentes",
                  "Bonnes pratiques", "Projet guidé", "Révision et synthèse"]

PRENOMS = ["Mohamed", "Yassine", "Omar", "Amine", "Youssef", "Hamza", "Mehdi", "Karim",
           "Sara", "Fatima", "Salma", "Imane", "Khadija", "Nadia", "Hiba", "Meryem",
           "Lucas", "Hugo", "Emma", "Chloé", "Léa", "Thomas", "Inès", "Adam", "Lina"]

NOMS = ["Alaoui", "Benali", "Chraibi", "Idrissi", "El Amrani", "Tazi", "Bennani",
        "Fassi", "Ouazzani", "Berrada", "Martin", "Bernard", "Dubois", "Moreau",
        "Laurent", "Diallo", "Traoré", "Ndiaye", "Haddad", "Mansouri"]

PAYS = ["Maroc", "Maroc", "Maroc", "France", "France", "Sénégal", "Tunisie",
        "Algérie", "Côte d'Ivoire", "Belgique", "Canada"]

DATE_DEBUT = datetime(2024, 1, 1)


def date_aleatoire(debut, nb_jours_max):
    """Renvoie une date entre debut et debut + nb_jours_max."""
    return debut + timedelta(days=random.randint(0, nb_jours_max),
                             minutes=random.randint(0, 24 * 60))


def inserer_par_paquets(collection, documents):
    """Insère une liste de documents avec insert_many, par paquets."""
    for i in range(0, len(documents), TAILLE_PAQUET):
        collection.insert_many(documents[i:i + TAILLE_PAQUET])


# ---------------------------------------------------------------
# Génération des cours et des quiz
# ---------------------------------------------------------------

def generer_cours():
    """Crée les 100 cours. Renvoie la liste des cours et des paramètres
    cachés par cours (difficulté, taux d'abandon...) qui servent ensuite
    à rendre les statistiques différentes d'un cours à l'autre."""
    combinaisons = [(s, suffixe) for suffixe in SUFFIXES for s in SUJETS]
    choisis = random.sample(combinaisons, NB_COURS)

    cours = []
    parametres = {}
    for numero, (sujet, suffixe) in enumerate(choisis, start=1):
        # le niveau doit rester cohérent avec le titre
        if suffixe == "les bases":
            niveau = "debutant"
        elif suffixe == "niveau avancé":
            niveau = "avance"
        else:
            niveau = random.choice(NIVEAUX)
        nb_modules = random.randint(3, 10)  # la structure varie d'un cours à l'autre
        avec_exercices = random.random() < 0.7  # certains cours n'ont aucun exercice

        modules = []
        titres = random.sample(TITRES_MODULES, nb_modules)
        for ordre in range(1, nb_modules + 1):
            videos = []
            for v in range(random.randint(1, 4)):
                videos.append({"titre": f"Vidéo {v + 1} : {titres[ordre - 1].lower()}",
                               "duree_minutes": random.randint(5, 25)})
            module = {
                "ordre": ordre,
                "titre": titres[ordre - 1],
                "duree_prevue": sum(v["duree_minutes"] for v in videos) + random.randint(10, 40),
                "videos": videos,
            }
            # le champ exercices n'existe que pour certains modules
            if avec_exercices and random.random() < 0.8:
                module["exercices"] = [
                    {"enonce": f"Exercice {e + 1} sur {sujet}", "difficulte": random.randint(1, 3)}
                    for e in range(random.randint(1, 3))
                ]
            modules.append(module)

        document = {
            "_id": numero,
            "titre": f"{sujet} : {suffixe}",
            "categorie": SUJETS[sujet],
            "niveau": niveau,
            "description": f"Ce cours de niveau {niveau} présente {sujet}. "
                           f"Il contient {nb_modules} modules avec des vidéos"
                           + (" et des exercices." if avec_exercices else "."),
            "tags": [sujet.lower()] + random.sample(MOTS_TAGS, random.randint(1, 3)),
            "date_creation": date_aleatoire(datetime(2023, 1, 1), 360),
            "modules": modules,
        }
        # champ optionnel : seulement pour les cours de niveau avancé
        if niveau == "avance":
            document["prerequis"] = random.sample(list(SUJETS), 2)
        cours.append(document)

        # paramètres cachés (non stockés) qui font varier les statistiques
        parametres[numero] = {
            "taux_abandon": random.uniform(0.05, 0.50),
            "facilite": random.uniform(0.35, 0.90),   # chance de bien répondre
            "vitesse": random.uniform(0.7, 1.6),      # multiplie le temps passé
            "popularite": random.uniform(0.2, 3.0),   # poids pour le choix du cours
        }
    return cours, parametres


def generer_quiz(cours):
    """Crée des quiz pour une partie des modules de chaque cours."""
    tous_les_quiz = []
    id_quiz = 1
    for c in cours:
        for module in c["modules"]:
            if random.random() < 0.6:  # environ 60 % des modules ont un quiz
                questions = []
                for q in range(random.randint(3, 6)):
                    choix = ["Réponse A", "Réponse B", "Réponse C", "Réponse D"]
                    questions.append({
                        "enonce": f"Question {q + 1} sur « {module['titre']} »",
                        "choix": choix,
                        "bonne_reponse": random.choice(choix),
                    })
                tous_les_quiz.append({
                    "_id": id_quiz,
                    "cours": c["_id"],            # référence vers cours
                    "module": module["ordre"],    # ordre du module dans le cours
                    "titre": f"Quiz {c['titre']} - module {module['ordre']}",
                    "questions": questions,
                })
                id_quiz += 1
    return tous_les_quiz


# ---------------------------------------------------------------
# Génération des apprenants, inscriptions et soumissions
# ---------------------------------------------------------------

def generer_apprenants():
    apprenants = []
    for numero in range(1, NB_APPRENANTS + 1):
        prenom = random.choice(PRENOMS)
        nom = random.choice(NOMS)
        email = f"{prenom}.{nom}{numero}@exemple.com".lower().replace(" ", "")
        apprenants.append({
            "_id": numero,
            "nom": f"{prenom} {nom}",
            "email": email,
            "pays": random.choice(PAYS),
            "date_inscription": date_aleatoire(DATE_DEBUT, 300),
        })
    return apprenants


def generer_inscriptions_et_soumissions(apprenants, cours, parametres, quiz):
    """Pour chaque apprenant, choisit quelques cours, simule sa progression
    et ses réponses aux quiz."""
    cours_par_id = {c["_id"]: c for c in cours}
    ids_cours = list(cours_par_id)
    poids = [parametres[i]["popularite"] for i in ids_cours]

    # quiz rangés par (cours, module) pour les retrouver vite
    quiz_par_module = {}
    for q in quiz:
        quiz_par_module[(q["cours"], q["module"])] = q

    inscriptions = []
    soumissions = []
    for a in apprenants:
        nb = random.randint(1, 5)  # en moyenne 3 inscriptions
        choisis = set()
        while len(choisis) < nb:
            choisis.add(random.choices(ids_cours, weights=poids)[0])

        for id_cours in choisis:
            c = cours_par_id[id_cours]
            p = parametres[id_cours]
            nb_modules = len(c["modules"])
            date_insc = date_aleatoire(a["date_inscription"], 60)

            # statut de l'inscription
            tirage = random.random()
            if tirage < p["taux_abandon"]:
                statut = "abandonne"
                nb_suivis = random.randint(1, nb_modules)
                nb_termines = nb_suivis - 1  # le dernier module n'est pas fini
            elif tirage < p["taux_abandon"] + 0.4:
                statut = "termine"
                nb_suivis = nb_termines = nb_modules
            else:
                statut = "en_cours"
                nb_suivis = random.randint(1, nb_modules)
                nb_termines = random.randint(nb_suivis - 1, nb_suivis)
                if nb_termines == nb_modules:
                    nb_termines = nb_modules - 1

            modules_suivis = []
            for module in c["modules"][:nb_suivis]:
                termine = module["ordre"] <= nb_termines
                temps = module["duree_prevue"] * p["vitesse"] * random.uniform(0.6, 1.5)
                if not termine:
                    temps = temps * random.uniform(0.1, 0.7)
                modules_suivis.append({
                    "ordre": module["ordre"],
                    "temps_minutes": round(temps),
                    "termine": termine,
                })

                # si le module a un quiz et qu'il est terminé, l'apprenant le passe
                q = quiz_par_module.get((id_cours, module["ordre"]))
                if q is not None and termine:
                    nb_questions = len(q["questions"])
                    bonnes = sum(1 for _ in range(nb_questions) if random.random() < p["facilite"])
                    score = round(100 * bonnes / nb_questions)
                    soumissions.append({
                        "apprenant": a["_id"],
                        "quiz": q["_id"],
                        "cours": id_cours,
                        "score": score,
                        "reussi": score >= 60,  # seuil de réussite : 60 %
                        "date": date_insc + timedelta(days=module["ordre"] * random.randint(1, 5)),
                    })

            inscriptions.append({
                "apprenant": a["_id"],   # référence vers apprenants
                "cours": id_cours,       # référence vers cours
                "date": date_insc,
                "statut": statut,
                "modules_suivis": modules_suivis,
            })
    return inscriptions, soumissions


# ---------------------------------------------------------------
# Export pour la partie Redis
# ---------------------------------------------------------------

def exporter_pour_redis(apprenants, cours):
    os.makedirs(DOSSIER_DATA, exist_ok=True)
    with open(os.path.join(DOSSIER_DATA, "ids_apprenants.txt"), "w", encoding="utf-8") as f:
        for a in apprenants:
            f.write(f"{a['_id']}\n")

    liste = [{"id": c["_id"], "titre": c["titre"], "nb_modules": len(c["modules"])} for c in cours]
    with open(os.path.join(DOSSIER_DATA, "cours.json"), "w", encoding="utf-8") as f:
        json.dump(liste, f, ensure_ascii=False, indent=2)


# ---------------------------------------------------------------
# Programme principal
# ---------------------------------------------------------------

def main():
    client = MongoClient(MONGO_URI)
    db = client[NOM_BASE]

    # on vide les collections pour pouvoir relancer le script
    for nom in ["cours", "quiz", "apprenants", "inscriptions", "soumissions"]:
        db[nom].drop()

    print("Génération des cours et des quiz...")
    cours, parametres = generer_cours()
    quiz = generer_quiz(cours)

    print("Génération des apprenants...")
    apprenants = generer_apprenants()

    print("Génération des inscriptions et des soumissions...")
    inscriptions, soumissions = generer_inscriptions_et_soumissions(apprenants, cours, parametres, quiz)

    print("Insertion dans MongoDB...")
    inserer_par_paquets(db.cours, cours)
    inserer_par_paquets(db.quiz, quiz)
    inserer_par_paquets(db.apprenants, apprenants)
    inserer_par_paquets(db.inscriptions, inscriptions)
    inserer_par_paquets(db.soumissions, soumissions)

    exporter_pour_redis(apprenants, cours)

    print("Terminé. Nombre de documents :")
    for nom in ["cours", "quiz", "apprenants", "inscriptions", "soumissions"]:
        print(f"  {nom} : {db[nom].count_documents({})}")
    print("Fichiers data/ids_apprenants.txt et data/cours.json écrits.")


if __name__ == "__main__":
    main()
