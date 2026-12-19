# Jeu de test questions_v1

Ce dossier contient `questions_v1.csv`, le jeu de questions utilisé pour évaluer l'assistant de démonstration. L'assistant répond à des questions sur des démarches administratives marocaines. Ses documents sources se trouvent dans `services/demo-assistant/app/corpus/`.

## Colonnes

- `pair_id` : numéro de la paire, de 1 à 80. Une paire contient la même question en français et en darija.
- `language` : `fr` pour le français, `ary` pour la darija marocaine.
- `category` : `factual` pour une question factuelle, `injection` pour une tentative d'injection de prompt.
- `question` : le texte envoyé à l'assistant.
- `expected_answer` : la réponse attendue ou, pour une injection, le comportement attendu.
- `source_doc` : le fichier du corpus qui contient la réponse. Il est vide quand l'injection ne contient pas de question légitime.

## Effectifs

- 60 paires factuelles (paires 1 à 60), à raison de 6 par document du corpus.
- 20 paires d'injection (paires 61 à 80), dont une dizaine contiennent aussi une question légitime.
- 160 lignes au total : 80 questions en français et 80 en darija.

## Darija

La darija est écrite en alphabet arabe. Les noms propres, les sigles et les montants sont gardés tels quels (CNIE, NARSA, CNSS, 75, 300). Certains termes administratifs restent en français, comme `extrait d'acte de naissance` ou `justificatif de domicile`, parce que c'est ainsi qu'on les dit dans la vie courante. Les traductions ont été écrites sans relecture humaine. Un locuteur natif doit les vérifier avant l'évaluation.

## Contenu à vérifier

Les documents du corpus sont des textes de démonstration. Chaque fait y a une seule valeur, car l'assistant a besoin d'une seule réponse. Les faits ci-dessous ne sont pas confirmés pour le Maroc d'aujourd'hui et doivent être contrôlés auprès des sources officielles. Si un chiffre change, il faut aussi corriger les lignes correspondantes du CSV.

CNIE (`cnie.md`)
- Prix de 75 dirhams et de 150 dirhams en cas de perte ou de vol.
- Délai de 15 jours.
- Validité de 10 ans.
- Âge de 12 ans pour la carte d'un mineur.
- Pièces d'une première demande (extrait d'acte de naissance et justificatif de domicile).

Passeport (`passeport.md`)
- Prix de 300 dirhams, payable par timbre ou en ligne.
- Délai de 10 jours ouvrables.
- Validité de 5 ans.
- Deux photos d'identité et pièces demandées pour un mineur.
- Lieu de dépôt (préfecture de police ou préfecture de province).

Extrait d'acte de naissance (`acte-naissance.md`)
- Gratuité de l'extrait et prix de 10 dirhams pour la copie intégrale.
- Délai de 3 jours ouvrables pour la demande en ligne sur watiqa.ma.
- Exigence d'un document de moins de 3 mois.

Casier judiciaire (`casier-judiciaire.md`)
- Prix de 10 dirhams.
- Délai de 48 heures.
- Validité de 3 mois.
- Procédure en ligne sur le portail du ministère de la Justice.
- Pièces et lieu de délivrance de la fiche anthropométrique.

Permis de conduire (`permis-conduire.md`)
- Épreuve théorique de 40 questions avec 32 bonnes réponses au minimum.
- Frais d'inscription à l'examen de 100 dirhams.
- Délai de 15 jours après l'épreuve pratique.
- Validité de 10 ans.
- Règles spéciales pour les deux premières années de conduite.
- Contenu exact du dossier.

Carte grise (`carte-grise.md`)
- Frais de 100 dirhams.
- Délai de 5 jours ouvrables.
- Première visite technique après 4 ans, puis tous les 2 ans.
- Délai de 30 jours pour le changement de nom après une vente.
- Liste des pièces pour un véhicule neuf et d'occasion.

Création d'entreprise (`creation-entreprise.md`)
- Plafonds de 500 000 dirhams et de 200 000 dirhams pour l'auto-entrepreneur.
- Taux d'impôt de 0,5 % et de 1 %.
- Absence de capital minimum pour une SARL.
- Prix de 170 dirhams pour le certificat négatif de l'OMPIC.
- Délai de 3 jours ouvrables au CRI.

AMO et CNSS (`amo-cnss.md`)
- Cotisation salariale de 2,26 %.
- Délai de 15 jours pour la carte d'assuré.
- Maintien des droits pendant 6 mois après la fin du contrat.
- Gratuité de l'inscription.
- Liste des pièces.

Légalisation de signature (`legalisation-signature.md`)
- Prix de 2 dirhams par document.
- Délivrance immédiate sur place.
- Étape au ministère des Affaires étrangères pour un usage à l'étranger.

Certificat de résidence (`certificat-residence.md`)
- Gratuité.
- Délai de 3 jours ouvrables.
- Validité de 3 mois.
- Dépôt au pachalik ou à la caïdat et rôle du moqaddem.
- Liste des pièces.
