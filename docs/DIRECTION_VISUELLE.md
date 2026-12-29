# Direction visuelle de l'application Wpsass

## Intention

Wpsass doit donner l'impression d'un atelier de création sérieux : calme, lisible, précis. Le site du client reste la vedette. L'interface Wpsass utilise une palette retenue et ne colore pas artificiellement l'aperçu du site construit. Les sites clients reçoivent chacun leur propre direction artistique issue du brief.

## Système visuel Wpsass

| Jeton | Valeur proposée | Usage |
| --- | --- | --- |
| `ink` | `#17252C` | Texte principal et surfaces sombres. |
| `paper` | `#F7F8F5` | Fond des pages publiques et du tableau de bord. |
| `surface` | `#FFFFFF` | Cartes, champs et conversation. |
| `line` | `#D8E0DC` | Bordures et séparateurs. |
| `accent` | `#087C70` | Action principale et progression active. |
| `accent-soft` | `#E4F3EE` | Sélection et étapes achevées. |
| `warning` | `#9A5A16` | Information attendue, sans dramatisation. |
| `error` | `#B33A3A` | Défaut réel et action échouée. |

Utiliser une police sans empattement lisible pour l'interface et une échelle cohérente (12, 14, 16, 20, 28, 40 px selon le contexte). Largeur de lecture des textes limitée ; espaces sur une grille de 4 px, avec unités usuelles 8/12/16/24/32. Coins de 10 à 16 px, ombres discrètes et bordures nettes. Les illustrations marketing éventuelles doivent montrer de vrais écrans ou résultats autorisés, pas de faux témoignages ni de captures de sites clients sans accord.

## Composition des écrans

**Accueil public.** En-tête léger, phrase de valeur concrète, bouton « Créer mon site », aperçu d'un véritable atelier et trois bénéfices vérifiables. Puis fonctionnement en trois moments : décrire, voir, ajuster. La page précise que le site est WordPress et reste éditable. Le prix n'apparaît qu'après décision commerciale.

**Création.** Une carte centrale étroite avec les quatre champs. Le nom révèle l'adresse prévue ; la description donne un exemple utile, sans enfermer le client dans un type de site. La référence est annoncée comme facultative. Aucune page de questionnaire interminable, aucun choix technique Elementor/WooCommerce imposé au client.

**Atelier sur grand écran.** Barre supérieure : retour, nom, domaine, état, ouvrir WordPress. Sous cette barre, une zone d'aperçu d'environ deux tiers de la largeur et une colonne de conversation d'environ un tiers. Au-dessus de l'aperçu : page affichée, ordinateur/mobile, actualiser et date de la dernière vraie mise à jour. Sous l'aperçu : progression courte avec actions observables. La conversation garde le champ de message visible, le bouton micro et les questions en attente. L'aperçu est un navigateur du site réel, pas une maquette statique.

**Atelier sur téléphone.** Barre supérieure compacte, commutateur « Site » / « Discussion », aperçu plein écran disponible sans minuscule iframe côte à côte. Le champ de message et le micro restent accessibles dans la vue Discussion. Les questions ne masquent jamais durablement l'aperçu.

**Tableau de bord.** Grille de cartes de sites avec vignette réelle, nom, URL, état, dernière activité et action « Continuer ». Le site qui attend une réponse remonte en premier. État vide : une seule invitation à créer un site, avec exemple de description.

## Composants et états

Boutons principal/secondaire/destructif, champs avec aide et erreur, cartes de question, bulles de conversation, activité du chantier, notifications, cartes de site, navigation par pages, barre de progression, aperçu et dialogues de gestion. Chaque composant a états normal, focus, chargement, erreur et désactivé. Les tâches longues montrent l'étape réelle et le dernier événement, jamais une barre de pourcentage inventée. Une erreur conserve les saisies et propose une action utile.

Les événements de construction utilisent des verbes concrets : « WordPress installé », « Page d'accueil créée », « Version mobile vérifiée ». Éviter les annonces vagues (« magie en cours », « site prêt » avant vérification). La carte de question explique ce qui bloque et ce qui continue. Une publication réussie montre le lien HTTPS et les opérations effectivement testées.

## Règles d'accessibilité et de mouvement

Contraste vérifié, focus visible, ordre clavier logique, libellés de champs persistants, annonces accessibles pour nouveaux événements, transcription vocale éditable. Ne pas déplacer automatiquement le focus à chaque message de l'agent. Les animations signalent un changement d'état et respectent `prefers-reduced-motion`. L'aperçu doit avoir un titre et un contrôle pour l'ouvrir dans un onglet ; les problèmes de cookies ou de politique iframe doivent afficher une solution utilisable.
