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

## Standard des sites créés pour les clients

La direction artistique de chaque WordPress part de sa marque, de son public et de son objectif. Un style classique, sobre ou ludique peut être remarquable sans reprendre la même composition sur tous les sites. L'agent construit un système cohérent de typographie, couleurs, espaces, images, composants et variantes mobiles, puis soigne aussi les pages intérieures, le menu, les boutons, les formulaires et le pied de page. Les widgets Elementor natifs restent modifiables individuellement.

Le brief du client est un point de départ. L'agent ajoute de lui-même les pages, sections, appels à l'action, microtextes et détails d'accessibilité qui servent réellement le parcours du visiteur. Une petite modification après publication conserve la direction et les contenus existants. L'initiative ne permet pas d'inventer coordonnées, prix, certifications, témoignages ou résultats, ni d'activer une fonction non demandée qui entraîne un coût externe.

La qualité du contenu compte autant que l'apparence : titres précis, bénéfices compréhensibles, texte naturel, orthographe, cohérence du ton et informations vérifiables. Écarter les espaces vides sans intention, les sections répétées, les images de remplacement et le texte générique. Les animations apportent du relief par des transitions et interactions adaptées au style ; elles ne simulent pas une action métier, restent légères sur mobile et respectent `prefers-reduced-motion`.

Avant livraison, l'agent inspecte le site réel dans Chromium, critique le rendu et les textes, corrige les défauts, puis vérifie à nouveau. Pour une création ou une refonte, les pages importantes sont contrôlées en grand écran, à 390 px et à 320 px ; pour une modification ciblée, au moins la page touchée et les éléments partagés concernés. Le rapport de livraison nomme les pages et tailles réellement inspectées, les défauts corrigés et les fonctions testées.

## Composition des écrans

**Accueil public.** En-tête léger, phrase de valeur concrète, bouton « Créer mon site », aperçu d'un véritable atelier et trois bénéfices vérifiables. Puis fonctionnement en trois moments : décrire, voir, ajuster. La page précise que le site est WordPress et reste éditable. Le prix n'apparaît qu'après décision commerciale.

**Création.** Une carte centrale étroite avec les quatre champs. Le nom révèle l'adresse prévue ; la description donne un exemple utile, sans enfermer le client dans un type de site. La référence est annoncée comme facultative. Aucune page de questionnaire interminable, aucun choix technique Elementor/WooCommerce imposé au client.

**Atelier sur grand écran.** L'aperçu du vrai site WordPress occupe tout le viewport. Les commandes flottantes restent compactes ; le tiroir latéral rassemble la conversation, la navigation et les actions du site. L'utilisateur parcourt le site, sélectionne un élément et ouvre le tiroir pour demander une modification. La progression montre des actions réellement commencées.

**Atelier sur téléphone.** L'aperçu reste en plein écran ; le tiroir devient une feuille ouvrable et refermable. Le champ de message, les fichiers et le micro restent accessibles dans cette feuille. Les questions ne masquent jamais durablement l'aperçu.

**Tableau de bord.** Grille de cartes de sites avec vignette réelle, nom, URL, état, dernière activité et action « Continuer ». Le site qui attend une réponse remonte en premier. État vide : une seule invitation à créer un site, avec exemple de description.

## Composants et états

Boutons principal/secondaire/destructif, champs avec aide et erreur, cartes de question, bulles de conversation, activité du chantier, notifications, cartes de site, navigation par pages, barre de progression, aperçu et dialogues de gestion. Chaque composant a états normal, focus, chargement, erreur et désactivé. Les tâches longues montrent l'étape réelle et le dernier événement, jamais une barre de pourcentage inventée. Une erreur conserve les saisies et propose une action utile.

Les événements de construction utilisent des verbes concrets : « WordPress installé », « Page d'accueil créée », « Version mobile vérifiée ». Éviter les annonces vagues (« magie en cours », « site prêt » avant vérification). La carte de question explique ce qui bloque et ce qui continue. Une publication réussie montre le lien HTTPS et les opérations effectivement testées.

## Règles d'accessibilité et de mouvement

Contraste vérifié, focus visible, ordre clavier logique, libellés de champs persistants, annonces accessibles pour nouveaux événements, transcription vocale éditable. Ne pas déplacer automatiquement le focus à chaque message de l'agent. Les animations signalent un changement d'état et respectent `prefers-reduced-motion`. L'aperçu doit avoir un titre et un contrôle pour l'ouvrir dans un onglet ; les problèmes de cookies ou de politique iframe doivent afficher une solution utilisable.
