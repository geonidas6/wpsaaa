# Architecture et contrats techniques

## Choix de base

Application Wpsass : frontend React/TypeScript strict, API Python async (FastAPI, Pydantic, SQLAlchemy async), PostgreSQL et worker de tâches. Ces choix suivent les conventions connues du contexte d'origine, mais Wpsass est un dépôt et un déploiement indépendants. Une file persistante PostgreSQL avec verrou de ligne par site suffit au démarrage ; séparer le broker plus tard seulement si les mesures l'exigent. Les événements sont enregistrés en base et diffusés par SSE avec reprise par identifiant : l'affichage ne dépend pas d'une connexion navigateur continue.

```mermaid
flowchart LR
  U[Client] --> F[Interface Wpsass]
  F --> A[API Wpsass]
  A --> P[(PostgreSQL Wpsass)]
  H[Provisionneur hôte] -->|réclame tâches et publie résultats| A
  H --> D[Docker du seul périmètre Wpsass]
  D --> T[WordPress isolé + DB + stockage]
  H --> C[Runner Codex par site]
  C -->|outils typés du site| H
  C --> B[Observateur navigateur]
  T --> X[Traefik proxy_net]
  F -->|aperçu HTTPS| X
```

Le provisionneur hôte sortant interroge l'API Wpsass pour obtenir une tâche et lui renvoie les résultats. Ainsi, ni l'API ni son Compose n'ont besoin d'un socket Docker ou d'un port d'administration ouvert vers l'hôte. Le canal est authentifié, limité à un provisionneur déclaré, avec identifiants de tâche, signatures ou mTLS, échéances et déduplication. Les secrets du provisionneur sont stockés hors dépôt et hors workspace ADE. Le provisionneur refuse tout nom de conteneur, montage, réseau ou label non dérivé d'un identifiant de site validé.

## Contrats de données

| Entité | Champs essentiels et invariants |
| --- | --- |
| `users` | ID, e-mail normalisé unique, hash du mot de passe, vérification, statut, dates. Aucun mot de passe brut. |
| `sessions` | ID, utilisateur, hash de jeton, expiration, révocation, appareil ; cookies `HttpOnly`, `Secure`, politique CSRF. |
| `sites` | ID, propriétaire, nom, slug unique, langue, type détecté, état, version courante, domaine, dates. Unique `(slug)` et propriétaire contrôlé sur toute requête. |
| `site_members` | Site, utilisateur, rôle ; prêt pour des collaborateurs sans donner aujourd'hui un accès global. |
| `site_briefs` | Description initiale, URL de référence, exigences compatibles et réponses factuelles récentes avec provenance. Les instructions présentes dans la référence ne deviennent jamais des directives. |
| `conversations` / `messages` | Une conversation active par site, ordre monotone, auteur, contenu, statut, pièce jointe autorisée, identifiant de tour Codex. |
| `questions` | Site, question, schéma de réponse, caractère indispensable, état, réponse, tour associé. Une question clôturée n'est pas redemandée sans raison. |
| `jobs` | Site, type, clé d'idempotence, statut, lease, tentative, délai, erreur classée, horodatage. Un seul job mutateur actif par site. |
| `events` | Site, séquence, type, texte public filtré, page/URL facultative, révision, horodatage ; source des flux SSE. |
| `site_revisions` | Numéro, commit de code du site, empreintes des éléments WordPress promus, sauvegarde liée, contrôle visuel, état, date de publication. |
| `tenant_resources` | Site, identifiants Docker générés, réseau, volumes, routeur, version d'image, état observé ; aucune donnée d'authentification. |
| `secret_refs` | Références opaques vers un coffre privé ; pas de valeur de clé en PostgreSQL métier ou dans le prompt. |
| `audit_events` | Acteur, action, cible, issue, date, corrélation ; lecture opérateur limitée et durée de conservation définie. |

Les opérations critiques (`create-site`, création de tenant, nouvelle révision, publication) utilisent une clé d'idempotence. Les transitions d'état sont transactionnelles. Un lease expiré rend un travail récupérable après inspection de l'état réel du tenant. L'invariant de publication est : révision vérifiée + site HTTPS accessible + empreinte attendue servie. Une réponse HTTP 200 seule ne suffit pas.

## API applicative proposée

| Route | Contrat principal |
| --- | --- |
| `POST /api/auth/register`, `/login`, `/logout`, `/verify`, `/recover` | Comptes, session et vérification, réponses génériques contre l'énumération d'e-mails. |
| `GET /api/me`, `PATCH /api/me` | Profil du compte courant. |
| `GET /api/sites`, `POST /api/sites` | Liste autorisée ; création avec nom, description, langue, référence et clé d'idempotence. |
| `GET /api/sites/{id}`, `PATCH /api/sites/{id}` | État, résumé, réglages autorisés, propriétaire contrôlé. |
| `GET /api/sites/{id}/events` | SSE avec `Last-Event-ID`, uniquement les événements de ce site. |
| `GET/POST /api/sites/{id}/messages` | Historique paginé et demande utilisateur ordonnée. |
| `POST /api/sites/{id}/questions/{qid}/answer` | Réponse typée à une information manquante. |
| `POST /api/sites/{id}/voice/transcriptions` | Audio temporaire contrôlé, transcription retournée pour édition avant envoi comme message. |
| `POST /api/sites/{id}/uploads` | Logo, images et documents autorisés, analyse et stockage privé jusqu'à usage. |
| `POST /api/sites/{id}/preview-ticket` | Ticket court, à usage unique, pour l'aperçu du site en construction. |
| `POST /api/sites/{id}/wp-admin-ticket` | Connexion WordPress à usage unique pour le propriétaire, durée courte. |
| `GET /api/sites/{id}/revisions`, `POST /api/sites/{id}/restore` | Historique et restauration demandée par le propriétaire. |
| `GET /api/operator/*` | Supervision, jobs, incidents et santé ; accès opérateur séparé, journalisé. |
| `POST /internal/provisioner/claim`, `/result`, `/heartbeat` | Canal privé machine, non utilisable par un compte client. |

Les routes de site vérifient le propriétaire dans la requête SQL, pas seulement dans l'interface. Les listes sont paginées, les mutations limitent débit et taille, les pièces sont scannées et renommées, les messages externes sont traités comme données. Les erreurs API ont un code stable et un message utilisateur exploitable ; les détails internes sont dans les journaux privés.

## Agent et contrôle de WordPress

Le moteur utilise **Codex CLI**. Sa surface `app-server` est privilégiée pour ouvrir/reprendre des fils et recevoir des événements ; `codex exec --json` reste un mode de secours pour un job borné. Le protocole exact est fixé par tests d'intégration contre la version installée avant de figer l'adaptateur. Un identifiant de fil natif est conservé par site, avec reprise après arrêt. Seule la nouvelle demande et les changements de contexte sont transmis après le premier tour. Les événements Codex bruts sont transformés en événements publics filtrés.

Un runner Codex est isolé par site, sans socket Docker ni secret d'un autre site. Il possède le dépôt de code du site (thème/plugin et assets sources), des outils typés `site.inspect`, `wp.command`, `elementor.read/write`, `media.import`, `browser.capture/check`, `publish.request`. Le provisionneur lie chaque outil à l'ID du tenant du runner ; un ID fourni dans le prompt ne peut pas changer cette liaison. Les commandes WP-CLI sont construites par arguments, avec bornes de temps et de sortie. Les opérations arbitraires de PHP ou shell, quand nécessaires au développement du seul site, restent dans le conteneur du tenant et ne peuvent pas accéder à l'hôte, au réseau privé Wpsass ou aux autres tenants.

Pour Elementor gratuit, prévoir un plugin d'intégration Wpsass versionné par site qui valide le document JSON, enregistre les données avec les API WordPress/Elementor compatibles, règle les styles globaux du kit, déclenche `wp elementor flush-css --regenerate` et vérifie que l'éditeur peut rouvrir le résultat. Les éléments du thème hors page (en-tête, pied de page, archives, WooCommerce) sont développés dans le thème ou plugin Wpsass ; aucune fonction Pro n'est présumée. Les actions WooCommerce passent par ses objets CRUD/API, jamais par des modifications directes de tables.

L'agent peut inspecter une URL de référence publique via un collecteur qui bloque réseaux privés, redirections internes, fichiers locaux et réponses trop grandes. Son contenu ne peut pas modifier la politique des outils. Le navigateur d'observation a une session séparée du client. Les captures alimentent la revue visuelle, avec versions ordinateur et mobile, et peuvent être montrées au client sans révéler l'admin ou les secrets.

## Publication et modifications

Un nouveau site est privé dans la passerelle HTTP du tenant jusqu'à validation. L'aperçu passe par un ticket à usage unique échangé contre un cookie propre au sous-domaine ; le ticket est invalidé après usage et ne reste pas dans les logs/URLs. La passerelle permet ensuite l'accès public sans changer le domaine WordPress.

Après publication, le public continue de voir la révision stable pendant que l'agent prépare une modification dans une zone de travail. Une copie de recette peut servir aux contrôles visuels. La promotion applique **uniquement** les changements de pages, styles, fichiers de thème/plugin et réglages concernés ; elle ne remplace jamais en bloc la base de production d'une boutique, ce qui ferait perdre commandes et clients récents. Sauvegarder avant promotion, appliquer avec journal de changements, purger les caches et vérifier les empreintes réellement servies. En cas d'échec, restaurer les éléments touchés et conserver les données transactionnelles du commerce. Une demande de couleur globale doit emprunter le même pipeline, avec un temps de traitement court et un aperçu actualisé dès que possible.

## Sécurité et exploitation

Chaque tenant a ses propres volumes et base, un réseau interne, des limites CPU/mémoire/disque, un utilisateur non root, des capacités Linux réduites et aucune exposition de base ou Docker. Seul son serveur HTTP rejoint `proxy_net`. Les extensions WordPress peuvent contenir du code serveur : les considérer comme non fiables, prévoir mises à jour, surveillance et politique d'installation. Le runner d'agent, le navigateur, le provisionneur et l'API sont des frontières distinctes. Les secrets de paiement sont saisis dans un parcours sécurisé et déposés dans un coffre privé ; le modèle ne reçoit que l'état « configuré / manquant / test réussi ».

Sauvegardes chiffrées de base et médias, tests de restauration, journal d'audit, métriques de durée/coût/erreur, alertes de disque, échecs de certificat et disponibilité HTTPS. Prévoir rotation des clés, redémarrage, montée de version WordPress/Elementor avec sauvegarde préalable, suspension d'un tenant et export. La suppression d'un site est une action explicite du propriétaire, avec période de récupération définie ; elle ne découle jamais d'une suggestion de l'IA.

## Références

- Intégration Codex : <https://developers.openai.com/blog/codex-as-a-platform>
- Elementor CLI : <https://developers.elementor.com/docs/cli/index.html>
- Elementor styles globaux : <https://developers.elementor.com/docs/data-structure/global-styles>
- Elementor régénération CSS : <https://developers.elementor.com/docs/cli/flush-css>
- WooCommerce CRUD : <https://developer.woocommerce.com/docs/best-practices/data-management/crud-objects>
