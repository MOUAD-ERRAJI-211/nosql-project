// Temps moyen passé par module
//
// Chaque inscription contient un tableau modules_suivis
// (ordre du module, temps passé en minutes, terminé ou non).
// On "déplie" ce tableau avec $unwind, puis on regroupe par cours et par module
// pour calculer le temps moyen. Le $lookup vers cours donne le titre du cours.
//
// Lancement : mongosh --quiet aggregations/temps_moyen_module.js

db = db.getSiblingDB("plateforme_formation");

// 1) Les 10 modules où les apprenants passent le plus de temps en moyenne
print("--- 10 modules avec le temps moyen le plus élevé ---");
db.inscriptions.aggregate([
  { $unwind: "$modules_suivis" },
  {
    $group: {
      _id: { cours: "$cours", module: "$modules_suivis.ordre" },
      temps_moyen: { $avg: "$modules_suivis.temps_minutes" },
      nb_apprenants: { $sum: 1 }
    }
  },
  { $sort: { temps_moyen: -1 } },
  { $limit: 10 },
  {
    $lookup: {
      from: "cours",
      localField: "_id.cours",
      foreignField: "_id",
      as: "infos_cours"
    }
  },
  { $unwind: "$infos_cours" },
  {
    $project: {
      _id: 0,
      cours: "$_id.cours",
      titre_cours: "$infos_cours.titre",
      module: "$_id.module",
      temps_moyen_minutes: { $round: ["$temps_moyen", 1] },
      nb_apprenants: 1
    }
  }
]).forEach(r => printjson(r));

// 2) Détail module par module pour un cours (ici le cours 1)
// On ne garde que les modules terminés, pour comparer avec la durée prévue.
const idCours = 1;
print("\n--- Temps moyen par module du cours " + idCours + " (modules terminés) ---");
db.inscriptions.aggregate([
  { $match: { cours: idCours } },
  { $unwind: "$modules_suivis" },
  { $match: { "modules_suivis.termine": true } },
  {
    $group: {
      _id: "$modules_suivis.ordre",
      temps_moyen: { $avg: "$modules_suivis.temps_minutes" },
      nb_apprenants: { $sum: 1 }
    }
  },
  { $sort: { _id: 1 } },
  {
    $project: {
      _id: 0,
      module: "$_id",
      temps_moyen_minutes: { $round: ["$temps_moyen", 1] },
      nb_apprenants: 1
    }
  }
]).forEach(r => printjson(r));

// durée prévue des modules de ce cours, pour comparer
print("\nDurée prévue des modules du cours " + idCours + " :");
db.cours.find({ _id: idCours }, { titre: 1, "modules.ordre": 1, "modules.duree_prevue": 1 })
  .forEach(c => printjson(c));
