# Wpsass

Wpsass est un SaaS de création de sites WordPress par IA. Chaque client crée un compte, décrit son site en quelques champs, suit sa construction en direct, intervient par texte ou par voix et reçoit un site public fini sur `nomdusite.it-sefako.com`.

Le [dossier de conception](docs/CONCEPTION.md) fixe les décisions initiales. Le dossier complet précise [les écrans et parcours](docs/PRODUIT_UX.md), [la direction visuelle](docs/DIRECTION_VISUELLE.md), [l'architecture et les API](docs/ARCHITECTURE.md), [l'exploitation](docs/EXPLOITATION.md) et [la recette](docs/RECETTE.md). [AGENTS.md](AGENTS.md) donne à l'assistant qui reprendra ce projet les consignes essentielles. Ces fichiers décrivent le produit ; ils ne sont pas des états de pilotage ADE.

## Décisions validées

- Nouveau WordPress indépendant pour chaque site, avec Elementor gratuit.
- Codex CLI comme agent de construction, une conversation persistante par site.
- Nom du site, description, langue et URL de référence facultative à la création.
- Adresse automatique sous `it-sefako.com`, avec labels Traefik sur les conteneurs publics.
- L'IA agit sans demandes de confirmation ; elle pose des questions seulement pour obtenir des informations indispensables.
- Les clients peuvent accéder à `wp-admin`. La conception prévoit plusieurs sites par compte.
- Toute l'implémentation Wpsass reste dans `/opt/wpsass`, hors du dépôt ADE. Aucun fichier ADE ne doit être modifié pour ce projet.

## État du dépôt

Conception initiale uniquement. Aucun service Wpsass, WordPress client ou route publique n'a encore été créé.

Le projet ADE nommé Wpsass conserve pour l'instant son workspace vide. ADE ne lit pas automatiquement `/opt/wpsass` : pour une reprise ultérieure par ADE, il faudra lui fournir ce dépôt, par exemple via son parcours d'import d'un dépôt GitHub existant. Ce transfert ne fait pas partie de la présente conception.

## Décisions encore nécessaires avant la construction complète

- Modèle commercial : gratuit, abonnement ou paiement par site ; le produit ne doit pas inventer une facturation.
- Accès du provisionneur hôte à Docker et authentification privée de Codex CLI : procédure d'installation à valider sur l'hôte cible.
