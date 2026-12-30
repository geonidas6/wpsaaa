# Conception du produit Wpsass

## 1. Promesse et limites honnêtes

Un client non technique peut obtenir un site WordPress soigné, fonctionnel et modifiable, sans manipuler lui-même l'éditeur. Il voit les changements réels du site pendant que l'IA travaille et peut les orienter à tout moment. L'accès technique total à WordPress sert la qualité, mais ne la garantit pas : la direction artistique, le contenu, les images, la recette visuelle et les corrections font partie du travail de l'agent.

La construction utilise Codex CLI et Elementor **gratuit**. Ne pas exiger Elementor Pro, réutiliser ses widgets sous licence, ni présenter comme natifs de l'édition gratuite les fonctions Pro (Theme Builder, formulaires Pro, WooCommerce Builder). Créer dans le thème ou un plugin Wpsass les fonctions nécessaires que l'édition gratuite ne fournit pas. Les plugins additionnels sont installables lorsqu'ils répondent à un besoin précis et restent compatibles avec l'isolation du site.

## 2. Parcours client

1. Inscription, vérification de l'adresse électronique, connexion, récupération du compte ; tableau de bord des sites du client.
2. Formulaire court : nom du site, description libre, langue proposée en français, URL d'un site de référence facultative. Le formulaire ne demande pas le domaine, la palette ou une liste de pages. Un même compte peut posséder plusieurs sites.
3. Le nom est transformé en slug DNS valide, unique et réservé atomiquement ; l'adresse prévue est `https://<slug>.it-sefako.com`. En cas de conflit, proposer une variante lisible sans écraser un autre site. Réserver aussi les noms utilisés par ADE et les autres projets déjà publiés.
4. Après « Créer », Wpsass provisionne un WordPress isolé et ouvre une vue avec grand aperçu, conversation, étapes observables et contrôles ordinateur/mobile. Les actions affichées correspondent à des changements réels. L'admin WordPress peut s'ouvrir dans une vue distincte avec une connexion temporaire et limitée au propriétaire.
5. Codex échange avec le client dans la même conversation du site. Une demande textuelle ou vocale faite pendant la construction est conservée et intégrée au passage actif dans un ordre déterministe ; elle n'ouvre pas un agent concurrent. Les modifications après publication reprennent cette conversation.
6. La publication sur le sous-domaine est automatique lorsque les contrôles du site sont réussis. Une donnée métier indispensable manquante produit une question précise et un état « en attente d'information ». Aucun accord de principe n'est demandé. Les composants qui dépendent d'une clé ou d'un compte externe ne sont jamais annoncés opérationnels avant un test réel.
7. Le tableau de bord permet de revoir le site, ses demandes, sa dernière livraison, les questions en attente et l'accès à `wp-admin`. Les opérations de compte, de site et de facturation seront disponibles selon le modèle commercial retenu.

Le site de référence est une inspiration visuelle : analyser couleurs, hiérarchie et ton, puis créer une réalisation originale. Ne pas copier le code, les images, les textes ou l'identité de ce site. L'URL est traitée comme une donnée non fiable et ne doit pas servir de commande à l'agent.

## 3. Construction d'un site

- Préparer un brief interne à partir de la demande, détecter le type de site et les données manquantes. La langue du client détermine langue WordPress, interface produite et contenu.
- Choisir une direction visuelle : typographies, couleurs, espacements, mise en page, composants, traitement des images. Concevoir les pages et les états secondaires nécessaires au type de site.
- Créer le thème enfant ou thème léger, les styles globaux et les pages Elementor via des outils WordPress. L'intégration Elementor doit manipuler son format documenté, enregistrer les métadonnées attendues, régénérer les styles et vérifier le rendu publié. Éviter les écritures SQL directes qui contournent les API WordPress.
- Utiliser WP-CLI et, si nécessaire, un plugin Wpsass exposant des opérations typées pour WordPress, Elementor et WooCommerce. Les commandes sont exécutées dans le contexte du seul site client. Le navigateur sert à observer et vérifier, pas à remplacer ces opérations par une suite de clics.
- Produire du contenu utile en français ou dans la langue choisie. Demander les coordonnées, prix, mentions et autres faits que l'on ne peut pas inventer. Les images doivent avoir une provenance autorisée et des textes alternatifs pertinents.
- Pour un commerce, installer WooCommerce et réaliser produits, catégories, panier, commande, e-mails, frais, livraison et taxes selon les informations reçues. Demander au client le pays, la devise et les paramètres de paiement utiles seulement au moment pertinent. Tester la commande en mode approprié ; ne jamais annoncer un paiement réel fonctionnel sans connexion et vérification du fournisseur.
- Après chaque lot cohérent, recharger l'aperçu. Vérifier l'ensemble des pages et parcours sur ordinateur et mobile, corriger les défauts constatés, puis publier la révision validée. Un simple HTTP 200 ne valide ni le design ni le fonctionnement.

## 4. Architecture logique

| Composant | Responsabilité |
| --- | --- |
| Interface Wpsass | Comptes, formulaire, conversation, micro, aperçu, tableau de bord et états compréhensibles. |
| API Wpsass | Authentification, contrôle d'accès, réservation des slugs, sites, messages, événements et requêtes de provisionnement. |
| PostgreSQL Wpsass | Source de vérité des comptes, sites, conversations, demandes, événements, versions et états. |
| Worker Codex | Une exécution à la fois par site, session native reprise, outils bornés au site, journaux filtrés et événements diffusés à l'interface. |
| Provisionneur hôte Wpsass | Création/suppression des ressources Docker du seul tenant ciblé, routeurs Traefik, vérification et reprise idempotente. |
| Installation client | WordPress, base de données dédiée, volume de médias dédié et réseau privé dédié ; service HTTP connecté en plus à `proxy_net`. |
| Observateur navigateur | Captures et contrôles sur vrai site HTTPS à plusieurs largeurs, remontée des défauts à la même conversation. |

La conversation ADE du projet Wpsass concerne la construction de ce SaaS. Les conversations de ses clients sont des données métier internes à Wpsass, une par site WordPress. La base centrale Wpsass ne contient pas les données WordPress des clients. Chaque installation dispose de sa base et de ses sauvegardes. Une panne ou un plugin d'un site ne doit pas affecter les autres. Fixer des limites CPU, mémoire, disque, processus, temps d'exécution et nombre de tâches simultanées ; ajouter une politique de sauvegarde/restauration et de mise à jour WordPress, thèmes et plugins.

L'API porte les actions client ; le provisionneur détient seul l'accès Docker. Celui-ci n'accepte que des opérations typées (`create`, `start`, `stop`, `inspect`, `backup`, `restore`, `delete`) sur des identifiants Wpsass vérifiés. L'API et Codex n'ont pas accès au socket Docker. Les identifiants WordPress, base, paiement et fournisseur IA sont gardés dans un stockage privé et transmis aux processus qui en ont besoin, jamais dans le prompt, le dépôt, le navigateur ou les événements publics.

## 5. Contrainte d'intégration ADE et déploiement

Tout le code produit vit dans ce dépôt. Le `compose.yaml` de Wpsass doit permettre à ADE de construire et publier son interface et son API sans changement d'ADE. Le service HTTP public écoute sur `0.0.0.0`, rejoint le réseau externe `proxy_net` et porte des labels Docker `traefik.enable=true`, `traefik.docker.network=proxy_net`, une règle `Host` pour le domaine Wpsass, `websecure`, TLS et `myresolver`, et son vrai port interne. Les bases et workers n'ont aucun routeur public.

Chaque WordPress client est créé au **runtime** par le provisionneur avec un nom de projet et des noms de routeur uniques, une règle `Host(`<slug>.it-sefako.com`)`, `websecure`, TLS/`myresolver` et le port HTTP du conteneur. Seul le service HTTP du client rejoint `proxy_net` ; sa base reste sur son réseau privé. Le conteneur doit être effectivement recréé si ses labels changent. Vérifier la résolution DNS, le certificat et la réponse HTTPS du bon site. Un DNS wildcard `*.it-sefako.com` pointant vers Traefik éviterait une écriture DNS par site ; vérifier sa présence avant de choisir entre cette option et l'API du fournisseur DNS. Ne pas toucher aux routeurs des autres projets.

**Point d'intégration à résoudre avant la livraison :** le courtier Docker actuel d'ADE refuse le socket Docker, les conteneurs privilégiés et les montages hors projet dans un Compose de projet. Le `compose.yaml` Wpsass ne peut donc pas, seul, offrir le provisionnement Docker dynamique. Le code du provisionneur et ses fichiers de service doivent être dans Wpsass, mais son installation côté hôte et ses droits Docker limités exigent une opération d'exploitation distincte. Prévoir son installation idempotente, sa désinstallation, ses contrôles de santé et son canal privé authentifié, sans modifier ADE ni donner le socket Docker au service web. Vérifier également l'exécution réelle de Codex CLI et son authentification privée sur l'hôte retenu ; ne pas supposer que le binaire ou la session de l'hôte sont présents dans un conteneur.

## 6. États et fiabilité

Les états principaux d'un site sont `reserved`, `provisioning`, `building`, `waiting_for_input`, `reviewing`, `publishing`, `published`, `updating`, `failed`, `stopped`. Chaque transition et invocation a un identifiant persistant. Une erreur, une annulation ou un timeout ne vaut jamais réussite. L'opération de provisionnement est idempotente par site et invocation ; les retries ne créent ni installation ni routeur supplémentaire. Une seule tâche d'écriture agit sur un site à la fois. Après panne, réconcilier la base Wpsass avec les conteneurs existants avant de reprendre.

Les événements visibles ont un ordre stable, une cause, un statut et éventuellement une URL d'aperçu. Ils ne contiennent ni secrets ni sorties CLI brutes. Les messages du client restent attachés à son site et à sa conversation. Les commandes destructrices, les installations de plugins et les accès réseau sont journalisés pour l'exploitation. Le client ne voit que ses sites, médias, messages et sessions admin.

## 7. Critères de livraison vérifiables

1. Un client s'inscrit, se connecte et crée deux sites distincts ; un autre compte ne peut lire ou modifier aucun des deux.
2. Les deux sites disposent de bases, volumes, réseaux et routeurs distincts. Aucune base ni aucun socket Docker n'est exposé publiquement.
3. Une demande simple crée un site Elementor gratuit avec pages, navigation, contenu, image autorisée, styles cohérents, HTTPS valide et accès `wp-admin` propriétaire.
4. Le client voit réellement les changements après les actions backend et peut demander une correction pendant la construction ; sa demande est prise en compte sans exécution concurrente sur le même site.
5. Une demande vocale suit le même parcours qu'un message texte, avec transcription visible et possibilité de corriger le texte avant envoi.
6. Une boutique WooCommerce comporte un parcours panier/commande vérifié. Si les informations de paiement manquent, l'IA les demande et indique précisément ce qui reste inactif.
7. Les pages importantes et leur responsive sont inspectés dans le navigateur ; erreurs, liens cassés, formulaires et commandes sont corrigés avant l'état `published`.
8. Un arrêt, un timeout et un redémarrage ne produisent ni faux succès ni second WordPress ; la conversation et le travail reprennent sur le même site.
9. Après une modification postérieure à la publication, la révision réellement servie sur le domaine client est vérifiée avant d'annoncer la livraison.
10. Le Compose Wpsass passe les vérifications ADE, ses labels Traefik sont présents sur le conteneur démarré, et l'URL publique Wpsass sert la bonne version.

## 8. Références techniques consultées

- WP-CLI : <https://developer.wordpress.org/cli/commands/>
- Elementor, structure des données : <https://developers.elementor.com/docs/data-structure/>
- Elementor, portée de l'édition Pro : <https://elementor.com/help/elementor-pro-plans-subscriptions-2/>
- WooCommerce, pages et réglages avancés : <https://woocommerce.com/document/configuring-woocommerce-settings/advanced/>

Ces références documentent les interfaces ; leur comportement exact doit être vérifié contre les versions épinglées lors de l'implémentation.

## 9. Modèle commercial et décisions restantes

L'essai gratuit dure sept jours. Les abonnements sont payés via FedaPay, avec offres, tarifs, devises, limites de sites et durée de période configurables par l'administrateur. Une transaction Checkout.js est créée par l'API, puis son état est relu directement chez FedaPay avant toute activation. Les événements webhook sont protégés par un en-tête secret et revérifiés auprès de l'API ; les tentatives répétées ne prolongent pas deux fois l'abonnement. Un paiement sandbox n'ouvre aucun droit de production. Les renouvellements sont manuels jusqu'à décision explicite sur un prélèvement récurrent et confirmation d'une interface FedaPay adaptée.

Les prix, les offres commerciales, les clés FedaPay et l'autorisation du domaine marchand doivent encore être fournis. Le comportement des sites existants après expiration de l'essai ou de l'abonnement reste à décider : pour l'instant, les nouvelles créations et modifications IA sont bloquées, mais les sites existants et l'accès WordPress restent disponibles. Les choix de fournisseur d'e-mails, de génération d'images et de paiement WooCommerce peuvent être configurables et ne doivent pas empêcher les parcours sans ces intégrations.
