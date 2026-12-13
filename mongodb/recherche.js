// Recherche plein texte dans les cours
//
// 1) On crée un index texte sur titre, description et tags.
//    La langue par défaut est le français : les mots vides ("de", "la"...)
//    sont ignorés et les mots sont ramenés à leur racine.
// 2) On cherche avec $text et on trie par score de pertinence
//    (le score est obtenu avec { $meta: "textScore" }).
//
// Lancement : mongosh --quiet recherche.js

db = db.getSiblingDB("plateforme_formation");

// un seul index texte est autorisé par collection ; createIndex ne fait rien s'il existe déjà
db.cours.createIndex(
  { titre: "text", description: "text", tags: "text" },
  { name: "index_texte_cours", default_language: "french" }
);

function rechercher(texte) {
  print("\n--- Recherche : " + texte + " ---");
  const resultats = db.cours.find(
    { $text: { $search: texte } },
    { titre: 1, niveau: 1, tags: 1, score: { $meta: "textScore" } }
  ).sort({ score: { $meta: "textScore" }, _id: 1 }).limit(5).toArray();  // _id départage les égalités

  print("Nombre de cours trouvés : " + db.cours.countDocuments({ $text: { $search: texte } }));
  resultats.forEach(r => printjson(r));
}

// Exemple 1 : plusieurs mots, un cours qui contient l'un des mots est trouvé
rechercher("données visualisation");

// Exemple 2 : une expression exacte entre guillemets
rechercher("\"apprentissage automatique\"");

// Exemple 3 : un mot avec exclusion (le signe - retire les cours qui contiennent "avancé")
rechercher("docker -avancé");
