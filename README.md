# Wpsass

Wpsass est un SaaS de création de sites WordPress par IA. Chaque client crée un compte, décrit son site en quelques champs, suit sa construction en direct, intervient par texte ou par voix et reçoit un site public fini sur `nomdusite.it-sefako.com`.

Le [dossier de conception](docs/CONCEPTION.md) fixe les décisions initiales. Le dossier complet précise [les écrans et parcours](docs/PRODUIT_UX.md), [la direction visuelle](docs/DIRECTION_VISUELLE.md), [l'architecture et les API](docs/ARCHITECTURE.md), [la facturation](docs/FACTURATION.md), [l'exploitation](docs/EXPLOITATION.md) et [la recette](docs/RECETTE.md). [AGENTS.md](AGENTS.md) donne à l'assistant qui reprendra ce projet les consignes essentielles. Ces fichiers décrivent le produit ; ils ne sont pas des états de pilotage ADE.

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

Le [journal de livraison et de reprise](docs/REPRISE_ADE.md) indique les parcours réellement vérifiés, les composants installés hors Compose, les limites actuelles et les étapes restantes. Un espace d'administration permet de consulter les clients, sites, tâches, paiements et audits, de suspendre ou impersoner un client, d'accorder ou désactiver son abonnement, et d'arrêter ou redémarrer un site. L'essai gratuit dure **7 jours** à compter de l'inscription. Après l'essai, la création et les modifications par l'IA exigent un abonnement ; les sites existants et l'accès WordPress restent disponibles en attendant la décision de politique d'expiration. Les offres, tarifs, limites et clés FedaPay sont configurables dans l'administration. Aucun tarif ni clé FedaPay n'a été fourni, donc aucun paiement réel n'est actuellement proposé. Les paiements sandbox ne donnent jamais un abonnement réel. Le renouvellement est manuel par période.

Chaque carte de site mène à une page de gestion avec sauvegardes chiffrées, historique, restauration et suppression. Le studio permet de lancer une sauvegarde et montre son avancement. Le serveur refuse la création d'une archive pendant une modification IA ; l'administrateur règle le nombre maximal d'archives par site. Une restauration complète crée d'abord une sauvegarde de sécurité. Elle est bloquée si WooCommerce est actif, car écraser la base d'une boutique pourrait effacer des commandes récentes. Le parcours de restauration a été vérifié sur un WordPress jetable isolé ; les deux sites de recette existants n'ont pas été restaurés.

Dans l'aperçu du studio, « Sélectionner » permet de désigner jusqu'à cinq éléments Elementor, de rédiger une consigne pour chacun et d'envoyer le tout à Codex en une demande. Le repère visuel reste sur l'élément pendant la préparation. Le tiroir de consignes peut être fermé pour retrouver le grand aperçu. Les deux sites de recette installés ont reçu le pont de sélection ; un test navigateur réel a vérifié la sélection à 1440, 390 et 320 px sans déclencher de modification IA.

La vérification des adresses et la récupération de compte sont implémentées avec un SMTP optionnel configurable dans l'administration ; aucun serveur SMTP réel n'a encore été fourni ni testé. Les sauvegardes ne sont pas encore copiées hors de l'hôte. La plateforme n'est donc **pas prête pour une ouverture commerciale générale**.

Le projet ADE nommé Wpsass n'est pas synchronisé automatiquement avec `/opt/wpsass`. Aucun fichier ADE n'a été modifié. Pour une reprise ultérieure dans ADE, il faudra importer ce dépôt Git ou lui fournir un bundle Git ; les secrets de `/etc/wpsass`, les sauvegardes et les volumes clients restent sur l'hôte.
