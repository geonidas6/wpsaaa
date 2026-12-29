# Produit et expérience utilisateur

## Objectif

Wpsass s'adresse à une personne qui veut un site professionnel sans apprendre WordPress. La promesse observable est : « Décrivez votre activité, voyez votre site se construire, demandez des changements, repartez avec un site que vous pouvez administrer. » La conversation aide à préciser les faits manquants ; elle ne remplace ni le site ni son contrôle qualité.

## Navigation et écrans

| Écran | Contenu et actions |
| --- | --- |
| Accueil public | Proposition claire, exemples originaux de sites produits, fonctionnement, prix quand définis, connexion et création de compte. Pas de chiffres de performance inventés. |
| Inscription/connexion | E-mail, mot de passe, vérification, récupération, déconnexion des sessions. Erreurs compréhensibles et saisies conservées. |
| Tableau de bord | Sites du compte, miniature, domaine, état réel, dernière modification, question en attente ; créer, ouvrir et gérer un site. |
| Créer un site | Nom, description, langue (français proposé), référence visuelle facultative. Une seule action « Créer mon site ». Aide courte sous chaque champ. |
| Atelier du site | Grand aperçu dominant ; conversation et questions sur le côté ; barre d'état, choix ordinateur/mobile, pages, ouvrir le site et `wp-admin`. Sur mobile, aperçu et conversation deviennent deux vues commutables. |
| Gestion du site | Domaine, publication, langue, accès WordPress, sauvegardes, historique des changements, santé, stockage, suppression/export selon droits. |
| Compte | Profil, sécurité, sessions, notifications, export/suppression de compte ; abonnement seulement si un modèle commercial est décidé. |
| Exploitation Wpsass | Vue réservée à l'opérateur : tenants, tâches, coûts, erreurs, provisionnement, sauvegardes, santé et interventions tracées. Aucune exposition de secrets. |

## Premier parcours

1. Après vérification du compte, afficher le formulaire directement. La description peut être dictée, puis relue et modifiée avant envoi.
2. Afficher l'adresse calculée en direct. Réserver le slug atomiquement au clic ; les noms réservés et déjà utilisés sont indisponibles. Une correction de nom est proposée si nécessaire.
3. Créer l'enregistrement du site et ouvrir immédiatement l'atelier. Afficher « Préparation de WordPress » puis les étapes réellement commencées. L'utilisateur peut quitter la page : le travail continue ; à son retour, événements et conversation reprennent au même point.
4. Afficher des aperçus après chaque lot visible : identité, première page, autres pages, contenu, boutique éventuelle, corrections. Ne pas animer de faux curseur ni présenter une capture ancienne comme actuelle ; horodater l'aperçu.
5. Si un fait manque, présenter une carte unique et précise dans la conversation, avec exemples et champs adaptés. La réponse est enregistrée, et le chantier reprend sans nouveau formulaire général.
6. Quand le site est vérifié, afficher le domaine public, les pages livrées, ce qui fonctionne et, le cas échéant, les intégrations encore en attente d'une information réelle. Une intégration bloquée ne doit pas être présentée comme livrée.

## Conversation et intervention

Les messages acceptent texte, transcription vocale corrigée et pièces utiles (logo, photos, catalogue) avec contrôle de type et de taille. Le client peut écrire pendant l'exécution : le message reçoit une position dans la file du site, puis Codex le traite au prochain point cohérent. Un changement urgent de direction peut arrêter le passage en cours après un checkpoint durable, sans effacer le travail déjà valide. L'interface distingue « reçu », « en cours », « appliqué », « question » et « échec ».

Les réponses de l'IA sont courtes, expliquent le changement observable et donnent un lien vers la page concernée. Le client peut demander « mets le bleu en vert » ou « ajoute une boutique » après publication. Le même site, le même historique et la même session Codex sont repris. Pour un choix de paiement ou d'expédition, l'IA demande les données du fournisseur et fournit une aide ciblée ; elle ne demande aucune validation générale avant d'agir.

## Questions conditionnelles

Le formulaire initial reste court pour tous les types de clients. L'IA pose seulement les questions qu'elle ne peut pas résoudre honnêtement à partir du brief : raison sociale, contacts, pays, offres, prix, catalogue, livraison, comptes de paiement, mentions légales, images propres au client. Elle regroupe les questions liées pour éviter les allers-retours, indique pourquoi elles sont utiles et conserve les réponses pour les modifications futures. Une réponse peut être « je ne sais pas » ; le site progresse sur les parties indépendantes, tandis que la fonction concernée reste clairement non active.

## Qualité visible et accessibilité

La direction artistique est propre à chaque brief : typographie, couleurs, composition, rythme, iconographie, photographie et ton des textes. Les composants partagent des styles globaux ; le site n'est pas une collection de pages générées séparément. Prévoir navigation au clavier, contrastes, focus visible, textes alternatifs, formulaires étiquetés, états de chargement, erreur et vide, ainsi que responsive réel. Inspecter le rendu en viewport mobile avant publication. Le site de référence inspire la direction sans copie de ses médias, textes ou identité.

## Périmètre fonctionnel complet

- Site vitrine, portfolio, blog, catalogue, collecte de contacts et boutique WooCommerce selon la demande.
- Pages nécessaires au métier : accueil, offre/produit, à propos, contact et pages système associées ; navigation, pied de page, référencement de base, partage social et favicon.
- Pour la boutique : catalogue et variantes si nécessaires, panier, commande, e-mails, frais de livraison, taxes et paiement selon pays/fournisseur ; les clés externes restent requises et sont testées avant activation.
- Accès client à WordPress avec rôle propriétaire administrateur, ouverture via lien de connexion à usage unique et révocation possible. Les utilisateurs Wpsass ne voient jamais les identifiants techniques du site.
- Sauvegardes, restauration, mises à jour surveillées, export du site et suppression demandée explicitement par le propriétaire.

## États présentés au client

| État interne | Libellé client | Action possible |
| --- | --- | --- |
| `reserved` / `provisioning` | Préparation du site | Suivre, écrire une précision. |
| `building` / `reviewing` | Création et vérification | Suivre, commenter, dicter, répondre. |
| `waiting_for_input` | Votre réponse est nécessaire | Répondre aux faits demandés ; le reste peut continuer. |
| `publishing` | Mise en ligne | Suivre le contrôle HTTPS. |
| `published` | Site en ligne | Visiter, demander une modification, ouvrir WordPress. |
| `updating` | Modification en cours | Voir l'aperçu de travail ; le site public garde sa version stable. |
| `failed` / `stopped` | Intervention nécessaire / arrêté | Voir une cause utile, reprendre ou contacter l'assistance. |

## Décision commerciale ouverte

Le prix de Wpsass, les limites commerciales et les moyens de paiement de l'abonnement Wpsass n'ont pas été fournis. Le produit doit être conçu pour les ajouter sans modifier le modèle des sites ; aucun faux prix ni faux tunnel de paiement ne doit être publié. La boutique WooCommerce d'un client est distincte de la facturation de Wpsass.
