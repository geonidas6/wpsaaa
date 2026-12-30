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

Une première plateforme est déployée sur [wpsass.it-sefako.com](https://wpsass.it-sefako.com/). Elle comprend inscription et connexion, tableau de bord, création de sites, grand aperçu privé pendant la construction, conversation dans un tiroir, dictée selon le navigateur, affichage des identifiants WordPress au propriétaire, API, PostgreSQL, provisionneur hôte et runner Codex CLI isolé par site. Les WordPress créés disposent d'une base, de volumes, d'un réseau privé et d'une passerelle Traefik distincts. Elementor gratuit est installé automatiquement.

Le [journal de livraison et de reprise](docs/REPRISE_ADE.md) indique les parcours réellement vérifiés, les composants installés hors Compose, les limites actuelles et les étapes restantes. Un espace d'administration permet déjà de consulter les clients, sites, tâches et audits, de suspendre un client, de l'impersoner temporairement et d'arrêter ou redémarrer un site. Les sauvegardes chiffrées quotidiennes sont installées, mais la restauration en production n'est pas encore automatisée ni validée. Les inscriptions ne sont pas encore vérifiées par e-mail. Le parcours commercial prévu est un essai gratuit suivi d'abonnements ; ses tarifs, sa durée et son prestataire de paiement restent à configurer. La plateforme n'est donc **pas prête pour une ouverture commerciale générale**.

Le projet ADE nommé Wpsass n'est pas synchronisé automatiquement avec `/opt/wpsass`. Aucun fichier ADE n'a été modifié. Pour une reprise ultérieure dans ADE, il faudra importer ce dépôt Git ou lui fournir un bundle Git ; les secrets de `/etc/wpsass`, les sauvegardes et les volumes clients restent sur l'hôte.
