// Taux de réussite par quiz
//
// Pour chaque quiz : nombre de soumissions, nombre de réussites,
// taux de réussite en % et score moyen.
// $group sur la collection soumissions, puis $lookup vers quiz pour le titre.
// On affiche les 10 quiz les plus réussis et les 10 quiz les moins réussis.
//
// Lancement : mongosh --quiet aggregations/taux_reussite_quiz.js

db = db.getSiblingDB("plateforme_formation");

function tauxReussite(sensTri) {
  return db.soumissions.aggregate([
    {
      $group: {
        _id: "$quiz",
        nb_soumissions: { $sum: 1 },
        // reussi est un booléen : on compte 1 si vrai, 0 sinon
        nb_reussites: { $sum: { $cond: ["$reussi", 1, 0] } },
        score_moyen: { $avg: "$score" }
      }
    },
    // on ignore les quiz passés par trop peu d'apprenants
    { $match: { nb_soumissions: { $gte: 20 } } },
    {
      $lookup: {
        from: "quiz",
        localField: "_id",
        foreignField: "_id",
        as: "infos_quiz"
      }
    },
    { $unwind: "$infos_quiz" },
    {
      $project: {
        _id: 0,
        quiz: "$_id",
        titre: "$infos_quiz.titre",
        nb_soumissions: 1,
        nb_reussites: 1,
        taux_reussite: { $round: [{ $multiply: [{ $divide: ["$nb_reussites", "$nb_soumissions"] }, 100] }, 1] },
        score_moyen: { $round: ["$score_moyen", 1] }
      }
    },
    { $sort: { taux_reussite: sensTri, nb_soumissions: -1 } },
    { $limit: 10 }
  ]).toArray();
}

print("Nombre de quiz : " + db.quiz.countDocuments({}));
print("Nombre de soumissions : " + db.soumissions.countDocuments({}));
print("Nombre de soumissions réussies : " + db.soumissions.countDocuments({ reussi: true }));

print("\n--- 10 quiz les plus réussis ---");
tauxReussite(-1).forEach(r => printjson(r));

print("\n--- 10 quiz les moins réussis ---");
tauxReussite(1).forEach(r => printjson(r));
