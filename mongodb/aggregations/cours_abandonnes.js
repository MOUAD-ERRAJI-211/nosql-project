// Cours les plus abandonnés
//
// Pour chaque cours : nombre d'inscriptions, nombre d'abandons
// (statut "abandonne") et pourcentage d'abandon.
// $lookup vers cours pour le titre, tri décroissant, top 10.
// On ne garde que les cours avec au moins 30 inscriptions pour que
// le pourcentage ait un sens.
//
// Lancement : mongosh --quiet aggregations/cours_abandonnes.js

db = db.getSiblingDB("plateforme_formation");

print("Nombre total d'abandons : " + db.inscriptions.countDocuments({ statut: "abandonne" }));
print("Nombre total d'inscriptions : " + db.inscriptions.countDocuments({}));

print("\n--- Top 10 des cours les plus abandonnés (en pourcentage) ---");
db.inscriptions.aggregate([
  {
    $group: {
      _id: "$cours",
      nb_inscriptions: { $sum: 1 },
      nb_abandons: { $sum: { $cond: [{ $eq: ["$statut", "abandonne"] }, 1, 0] } }
    }
  },
  { $match: { nb_inscriptions: { $gte: 30 } } },
  {
    $project: {
      nb_inscriptions: 1,
      nb_abandons: 1,
      pourcentage_abandon: { $round: [{ $multiply: [{ $divide: ["$nb_abandons", "$nb_inscriptions"] }, 100] }, 1] }
    }
  },
  { $sort: { pourcentage_abandon: -1, nb_inscriptions: -1 } },
  { $limit: 10 },
  {
    $lookup: {
      from: "cours",
      localField: "_id",
      foreignField: "_id",
      as: "infos_cours"
    }
  },
  { $unwind: "$infos_cours" },
  {
    $project: {
      _id: 0,
      cours: "$_id",
      titre: "$infos_cours.titre",
      nb_inscriptions: 1,
      nb_abandons: 1,
      pourcentage_abandon: 1
    }
  }
]).forEach(r => printjson(r));
