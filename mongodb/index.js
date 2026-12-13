// Index et performance
//
// On compare une requête AVANT et APRÈS la création d'un index,
// avec explain("executionStats"), comme dans le TP sur les index.
// Ensuite on crée les autres index utiles aux agrégations.
//
// Lancement : mongosh --quiet index.js

db = db.getSiblingDB("plateforme_formation");

// on part d'une situation sans index (sauf _id) pour pouvoir relancer le script
db.inscriptions.dropIndexes();
db.soumissions.dropIndexes();

// affiche les informations importantes d'un explain
function resumer(explication) {
  const stats = explication.executionStats;
  // l'étape gagnante : COLLSCAN (parcours complet) ou IXSCAN (utilisation d'un index)
  let plan = explication.queryPlanner.winningPlan;
  if (plan.queryPlan) { plan = plan.queryPlan; }  // format des versions récentes
  const etapes = [];
  while (plan) {
    etapes.push(plan.stage);
    plan = plan.inputStage;
  }
  printjson({
    etapes: etapes.join(" <- "),
    nReturned: stats.nReturned,
    totalKeysExamined: stats.totalKeysExamined,
    totalDocsExamined: stats.totalDocsExamined,
    executionTimeMillis: stats.executionTimeMillis
  });
}

// ---------------------------------------------------------------
// Requête 1 : les abandons d'un cours (utile pour l'agrégation des abandons)
// ---------------------------------------------------------------
const filtre = { cours: 26, statut: "abandonne" };

print("=== Requête : db.inscriptions.find(" + JSON.stringify(filtre) + ") ===");
print("\nAVANT l'index :");
resumer(db.inscriptions.find(filtre).explain("executionStats"));

db.inscriptions.createIndex({ cours: 1, statut: 1 });

print("\nAPRÈS l'index { cours: 1, statut: 1 } :");
resumer(db.inscriptions.find(filtre).explain("executionStats"));

// ---------------------------------------------------------------
// Requête 2 : les soumissions d'un quiz
// ---------------------------------------------------------------
const filtreQuiz = { quiz: 325 };

print("\n=== Requête : db.soumissions.find(" + JSON.stringify(filtreQuiz) + ") ===");
print("\nAVANT l'index :");
resumer(db.soumissions.find(filtreQuiz).explain("executionStats"));

db.soumissions.createIndex({ quiz: 1 });

print("\nAPRÈS l'index { quiz: 1 } :");
resumer(db.soumissions.find(filtreQuiz).explain("executionStats"));

// ---------------------------------------------------------------
// Autres index utiles
// ---------------------------------------------------------------
db.inscriptions.createIndex({ statut: 1 });      // compter les abandons
db.inscriptions.createIndex({ apprenant: 1 });   // retrouver les cours d'un apprenant
db.soumissions.createIndex({ apprenant: 1 });    // retrouver les résultats d'un apprenant
db.quiz.createIndex({ cours: 1 });               // retrouver les quiz d'un cours

print("\nIndex de la collection inscriptions :");
db.inscriptions.getIndexes().forEach(i => printjson(i.key));
print("\nIndex de la collection soumissions :");
db.soumissions.getIndexes().forEach(i => printjson(i.key));
print("\nIndex de la collection quiz :");
db.quiz.getIndexes().forEach(i => printjson(i.key));
