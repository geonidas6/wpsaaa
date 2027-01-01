# Wpsass

Wpsass est un SaaS de création de sites WordPress par IA. Chaque client crée un compte, décrit son site en quelques champs, suit sa construction en direct, intervient par texte ou par voix et reçoit un site public fini sur `nomdusite.it-sefako.com`.

Le [dossier de conception](docs/CONCEPTION.md) fixe les décisions initiales. Le dossier complet précise [les écrans et parcours](docs/PRODUIT_UX.md), [la direction visuelle](docs/DIRECTION_VISUELLE.md), [l'architecture et les API](docs/ARCHITECTURE.md), [la facturation](docs/FACTURATION.md), [l'exploitation](docs/EXPLOITATION.md), [la recette](docs/RECETTE.md) et [les contrôles de qualité des sites](docs/QUALITE_SITES.md). [AGENTS.md](AGENTS.md) donne à l'assistant qui reprendra ce projet les consignes essentielles. Ces fichiers décrivent le produit ; ils ne sont pas des états de pilotage ADE.

## Décisions validées

- Nouveau WordPress indépendant pour chaque site, avec Elementor gratuit.
- Codex CLI comme agent de construction, une conversation persistante par site.
- Nom du site, courte description (même un mot), langue et URL de référence facultative à la création. Les erreurs de saisie indiquent le champ à corriger.
- Adresse automatique sous `it-sefako.com`, avec labels Traefik sur les conteneurs publics.
- L'IA agit sans demandes de confirmation ; elle pose des questions seulement pour obtenir des informations indispensables.
- Les clients peuvent accéder à `wp-admin`. La conception prévoit plusieurs sites par compte.
- Toute l'implémentation Wpsass reste dans `/opt/wpsass`, hors du dépôt ADE. Aucun fichier ADE ne doit être modifié pour ce projet.

## État du dépôt

Une première plateforme est déployée sur [wpsass.it-sefako.com](https://wpsass.it-sefako.com/). Elle comprend inscription et connexion, tableau de bord, création de sites, grand aperçu privé pendant la construction, conversation dans un tiroir, dictée selon le navigateur, affichage des identifiants WordPress au propriétaire, API, PostgreSQL, provisionneur hôte et runner Codex CLI isolé par site. Les WordPress créés disposent d'une base, de volumes, d'un réseau privé et d'une passerelle Traefik distincts. Elementor gratuit est installé automatiquement.

L'accueil public présente le parcours réel de création, les capacités WordPress/Elementor, les fichiers clients, les sauvegardes et les conditions d'une boutique WooCommerce. Son exemple visuel est une illustration originale, distincte des sites clients. Les effets de profondeur et d'apparition respectent le réglage de réduction des animations du navigateur. Les textes commerciaux évitent de promettre une durée d'essai ou un prix qui pourrait différer des paramètres administrateur actifs.

Le [journal de livraison et de reprise](docs/REPRISE_ADE.md) indique les parcours réellement vérifiés, les composants installés hors Compose, les limites actuelles et les étapes restantes. Un espace d'administration permet de consulter les clients, sites, tâches, paiements et audits, de suspendre ou impersoner un client, d'accorder ou désactiver son abonnement, et d'arrêter ou redémarrer un site. L'essai gratuit dure **7 jours** à compter de l'inscription. Après l'essai, la création et les modifications par l'IA exigent un abonnement ; les sites existants et l'accès WordPress restent disponibles en attendant la décision de politique d'expiration. Les offres, tarifs, limites et clés FedaPay sont configurables dans l'administration. Aucun tarif ni clé FedaPay n'a été fourni, donc aucun paiement réel n'est actuellement proposé. Les paiements sandbox ne donnent jamais un abonnement réel. Le renouvellement est manuel par période.

Chaque carte de site mène à une page de gestion avec sauvegardes chiffrées, historique, restauration et suppression. Le studio permet de lancer une sauvegarde et montre son avancement. Le serveur refuse la création d'une archive pendant une modification IA ; l'administrateur règle le nombre maximal d'archives par site. Une restauration complète crée d'abord une sauvegarde de sécurité. Elle est bloquée si WooCommerce est actif, car écraser la base d'une boutique pourrait effacer des commandes récentes. Le parcours de restauration a été vérifié sur un WordPress jetable isolé ; les deux sites de recette existants n'ont pas été restaurés.

Chaque sauvegarde peut être supprimée individuellement depuis Gestion du site, après saisie de « SUPPRIMER ». La suppression attend la fin de toute tâche active, fonctionne aussi si le site est arrêté, efface le fichier chiffré et retire sa fiche de la base. L'historique de l'opération reste visible ; une erreur remet la sauvegarde à disposition pour une nouvelle tentative.

Dans le studio, l'aperçu WordPress occupe tout l'écran. Le bouton « Atelier » ouvre un tiroir contenant la navigation, la gestion du site et la conversation. Le client peut joindre jusqu'à cinq fichiers par message (20 Mo chacun) : images, PDF, documents Word/LibreOffice, présentations, tableurs et fichiers texte. Les pièces jointes restent privées dans le volume Docker `wpsass_uploads`; l'assistant les reçoit dans son espace isolé et importe les images dans la médiathèque WordPress avant de les utiliser dans Elementor. Elles sont supprimées avec le site. Les sauvegardes chiffrées de la plateforme incluent désormais ce volume ; les sauvegardes individuelles WordPress couvrent les médias déjà importés.

La suppression d'un site est accessible depuis le bouton « Supprimer » de sa carte ou depuis Gestion du site. Elle demande de saisir le nom exact, puis retire son projet Docker, ses volumes, son réseau, ses archives individuelles, ses sources Codex, ses journaux associés et ses lignes PostgreSQL (conversation, tâches, événements, identifiants chiffrés et audits liés). La carte affiche l'état de suppression et disparaît lorsque le travail est terminé. L'admin peut supprimer un client après confirmation de son e-mail : ses sessions et liens de compte sont révoqués immédiatement, ses sites sont supprimés successivement, puis son compte, ses paiements et abonnements locaux disparaissent. Une tâche échouée peut être relancée depuis les détails du site. Les anciens clichés chiffrés de la **plateforme entière** conservent leurs données jusqu'à expiration de leur rétention ; les transactions détenues par FedaPay ne sont pas supprimées par Wpsass.

Dans l'aperçu du studio, « Sélectionner » permet de désigner jusqu'à cinq éléments Elementor, de rédiger une consigne pour chacun et d'envoyer le tout à Codex en une demande. Le repère visuel reste sur l'élément pendant la préparation. Le tiroir de consignes peut être fermé pour retrouver le grand aperçu. Les deux sites de recette installés ont reçu le pont de sélection ; un test navigateur réel a vérifié la sélection à 1440, 390 et 320 px sans déclencher de modification IA.

Le sélecteur vise aussi les éléments HTML à l'intérieur d'un widget Elementor : un titre, un paragraphe ou un lien est encadré individuellement, tandis que l'identifiant du widget reste disponible pour que Codex retrouve sa source. Un test sur le site éditorial de recette vérifie que le contour et le sélecteur correspondent exactement au `h1` et au paragraphe choisis.

Les demandes faites dans le chat ou à partir d'une sélection sont liées à une tâche Codex par leur identifiant de message. Le studio signale une tâche en attente ou en cours dans le tiroir et sur l'aperçu ; les changements WordPress déclenchent un rafraîchissement de l'iframe. Une demande réelle sur le site éditorial a été reprise et vérifiée : le titre « Autres escapades » est rendu en rouge dans l'aperçu sur ordinateur et mobile.

Pendant une tâche, les commentaires intermédiaires de Codex sont transmis comme étapes distinctes dans le chat du site, puis conservés avec la conversation. Le studio les reçoit en direct et signale les nouvelles étapes sur le bouton « Atelier » quand le tiroir est fermé. Le rapport final reste un message séparé ; les commandes et sorties brutes du CLI ne sont pas publiées au client. Les étapes sont limitées en fréquence et en nombre pour garder la conversation lisible.

Les nouvelles demandes de boutique déclenchent l'installation effective de WooCommerce et la création de ses pages Catalogue, Panier et Commande avant le passage Codex. Le catalogue WooCommerce est visible dans l'aperçu pendant la construction. L'atelier affiche les étapes reçues pendant l'exécution et recharge l'aperçu après les écritures WordPress ; ces étapes décrivent les actions vérifiables sans exposer les commandes ni les secrets. Le contrôle final exige WooCommerce actif et les pages créées. Un catalogue vide ne peut pas être annoncé comme une boutique terminée. Sur `carnet-des-jardins-imaginaires.it-sefako.com`, l'ancien panier JavaScript fictif a été retiré : `/boutique/` renvoie vers le vrai catalogue et le vrai panier WooCommerce. Les produits, prix, livraison, paiements et données légales attendent les informations du propriétaire ; aucune vente réelle n'a été vérifiée.

Les nouvelles pages de contenu et toute page modifiée par Codex doivent employer des conteneurs et widgets Elementor éditables séparément. Le provisionneur refuse les widgets HTML, les scripts et les formulaires HTML intégrés ; il recontrôle aussi les pages WordPress changées après le passage Codex, même si celui-ci a utilisé WP-CLI directement. Le prompt demande d'installer et de vérifier les extensions réelles nécessaires à la demande du client et de signaler toute donnée manquante. Ce contrôle structurel ne prouve pas à lui seul qu'une fonction métier est opérationnelle : chaque fonction requiert encore une vérification adaptée. Les pages WooCommerce de catalogue et de commande restent gérées par WooCommerce, car Elementor gratuit ne fournit pas son éditeur de boutique. Les pages déjà créées avec un grand widget HTML, notamment celles du site éditorial de recette, sont des pages héritées à reconstruire avec les widgets natifs ; une modification de ces pages par l'IA sera refusée tant que cette reconstruction n'est pas faite.

À chaque construction ou modification, Codex reçoit aussi un standard de qualité explicite : prendre les initiatives pertinentes au-delà du brief, choisir ou créer un thème adapté, rédiger des contenus précis, soigner les pages intérieures et les états mobiles, ajouter des animations utiles et accessibles, puis inspecter et corriger le vrai rendu avant livraison. Wpsass fournit un outil de déploiement des thèmes, thèmes enfants et extensions propres au site. Un navigateur garde la session d'aperçu privée, capture les pages et signale les défauts observables ; un nouveau site passe par une seconde correction visuelle avant la réponse finale. Une petite retouche reste ciblée ; l'assistant ne doit pas inventer des faits ni refaire le site hors demande. Ces contrôles ne garantissent pas à eux seuls une qualité visuelle subjective : les créations réelles restent à évaluer.

Une URL HTTPS mentionnée dans le brief est reconnue même si le champ « Site de référence » est vide. Lorsqu'il s'agit d'une refonte, le provisionneur dresse un inventaire limité des pages publiques et des médias repérés, puis demande à Codex de comparer les pages et éléments de marque du site source avec le WordPress livré. Codex doit produire une correspondance `source-map.json` : chaque page source accessible pointe vers une page WordPress publiée ou porte une raison précise de non-reprise. Le contrôle final vérifie cette correspondance et la provenance du média déclaré comme logo. Une page oubliée bloque la validation ; un contenu inaccessible, un logo non repris ou un inventaire tronqué laisse la refonte en attente d'information. Les médias d'une refonte peuvent être importés par leur ID d'inventaire : l'URL est téléchargée vers une adresse publique vérifiée et la provenance est enregistrée dans WordPress. Un SVG est converti en PNG avant import. Cette fonction n'est pas ouverte à une simple référence de style. Codex doit vérifier les droits du client sur les médias et signaler ceux qui ne sont pas accessibles ou réutilisables. Il exige aussi une revue visuelle des pages sur ordinateur et mobile, suivie de corrections. L'inventaire automatique est borné à 24 pages et ne garantit pas la reprise des espaces privés, fichiers inaccessibles ou fonctions qui exigent des identifiants ; ceux-ci doivent être signalés au client.

Les nouveaux sites démarrent désormais avec Hello Elementor et sans les pages WordPress de démonstration. Codex peut choisir un autre thème ou déployer son propre thème, thème enfant et extension par le pont hôte limité au site, puis les activer avec WP-CLI. Une revue Chromium conserve le cookie d'aperçu privé, produit des captures et détecte notamment les menus en double, pages de test, titres génériques, images cassées et produits sans photo. Wpsass demande une passe de correction dans le fil Codex ; pour un nouveau site, Codex doit aussi regarder les captures avec sa vision avant de conclure. [Les résultats des deux tests floraux et les limites restantes](docs/QUALITE_SITES.md) distinguent la validation fonctionnelle de la qualité artistique encore à améliorer.

Codex peut personnaliser un thème ou une extension du site avec du CSS et du JavaScript chargés par WordPress, tout en gardant les sections et contenus éditables dans Elementor. Il peut aussi dessiner une illustration originale, conserver sa source et sa provenance dans le dépôt du site, puis importer un PNG/WebP dans la médiathèque avec `site_tool.py asset`. Le contrôle navigateur vérifie également les noms accessibles, images sans alt, liens internes, erreurs JavaScript et un ajout au panier WooCommerce quand un produit de recette est disponible. Les résultats sont enregistrés pour le client et l'admin dans « Qualité du site ». Sans moyen de paiement actif, une boutique n'est pas déclarée achevée. Avant une modification IA d'un site déjà publié, Wpsass crée une sauvegarde de sécurité ; les changements restent néanmoins visibles pendant le travail tant qu'une vraie zone de recette et une promotion ciblée ne sont pas développées.

Clients et admins disposent de « Mon profil » pour modifier leur nom, e-mail, téléphone et mot de passe. L'admin voit également les fenêtres de quota du compte Codex utilisé par le serveur, avec le pourcentage restant et la réinitialisation. Ces limites concernent le compte serveur partagé, pas un quota individuel par client.

Dans Administration, l'admin choisit le modèle Codex pour les prochaines tâches dans une liste fournie par le compte Codex connecté au serveur ; l'option « Modèle par défaut du Codex CLI » laisse le CLI choisir. Le provisionneur synchronise cette liste chaque minute et l'API refuse les noms absents du catalogue. Le modèle est passé au CLI lors de la construction, y compris lors de la reprise d'un fil. Dans Clients → Essai / abonnement, l'admin peut attribuer une offre existante ou créer un accès manuel avec une durée et un nombre de sites, sans paiement ni offre publique. Chaque modification est inscrite dans le journal d'audit.

La vérification des adresses et la récupération de compte sont implémentées avec un SMTP optionnel configurable dans l'administration ; aucun serveur SMTP réel n'a encore été fourni ni testé. Les sauvegardes ne sont pas encore copiées hors de l'hôte. La plateforme n'est donc **pas prête pour une ouverture commerciale générale**.

Le code source est publié dans [geonidas6/wpsaaa](https://github.com/geonidas6/wpsaaa). Le projet ADE nommé Wpsass n'est pas synchronisé automatiquement avec `/opt/wpsass`. Aucun fichier ADE n'a été modifié. Pour une reprise ultérieure dans ADE, importer ce dépôt Git ou lui fournir un bundle Git ; les secrets de `/etc/wpsass`, les sauvegardes et les volumes clients restent sur l'hôte.

## Réinstaller sur un autre VPS (instance neuve)

Cette procédure crée une **nouvelle instance vide** sur un VPS Linux. Elle ne transfère aucun compte, site ou abonnement de l'ancien serveur. Préparer Docker Engine avec le plugin `docker compose`, Git, OpenSSL, Python 3 avec `cryptography` pour `/usr/bin/python3`, systemd, Traefik et Codex CLI authentifié. Exécuter les commandes avec un compte ayant les droits root. Prévoir assez de disque et de mémoire pour les WordPress clients, pas seulement pour la plateforme.

Avant la bascule DNS, configurer Traefik avec l'entrée HTTPS `websecure`, le résolveur TLS `myresolver` et le réseau Docker externe `proxy_net`. Faire pointer `wpsass.it-sefako.com` **et** `*.it-sefako.com` vers l'adresse publique du nouveau VPS ; ouvrir les ports 80 et 443. Le wildcard permet aux sous-domaines des clients de fonctionner sans enregistrement DNS individuel. Le code utilise actuellement ces noms et le chemin `/opt/wpsass` ; si vous changez de domaine, adaptez aussi `compose.yaml`, `backend/app/main.py`, `host/provisioner.py` et les URLs du frontend avant installation.

1. Cloner le dépôt sur le nouveau VPS et construire l'image du runner Codex :

   ```bash
   git clone https://github.com/geonidas6/wpsaaa.git /opt/wpsass
   cd /opt/wpsass
   docker compose version
   docker network inspect proxy_net
   docker build -t wpsass-agent:local -f host/agent.Dockerfile .
   ```

2. Créer les secrets privés. Générer des valeurs hexadécimales pour ne pas casser l'URL de connexion PostgreSQL. Ne jamais copier ce fichier dans Git ni dans un workspace ADE.

   ```bash
   install -d -m 700 /etc/wpsass /var/lib/wpsass
   umask 077
   printf 'WPSASS_DB_PASSWORD=%s\nWPSASS_PROVISIONER_TOKEN=%s\n' "$(openssl rand -hex 32)" "$(openssl rand -hex 32)" > /etc/wpsass/platform.env
   chmod 600 /etc/wpsass/platform.env
   ```

3. Installer Codex CLI et connecter le compte utilisé pour les créations de sites. Le provisionneur attend actuellement le binaire dans `/root/.codex/packages/standalone/current/bin/codex` et l'authentification dans `/root/.codex/auth.json`. Vérifier ces deux chemins et le module de chiffrement avant le démarrage :

   ```bash
   test -x /root/.codex/packages/standalone/current/bin/codex
   test -r /root/.codex/auth.json
   /usr/bin/python3 -c 'import cryptography'
   ```

4. Démarrer la plateforme, puis les services hôte :

   ```bash
   cd /opt/wpsass
   docker compose --env-file /etc/wpsass/platform.env -p wpsass up -d --build
   install -m 644 host/wpsass-provisioner.service host/wpsass-backup.service host/wpsass-backup.timer /etc/systemd/system/
   systemctl daemon-reload
   systemctl enable --now wpsass-provisioner.service wpsass-backup.timer
   curl -fsS https://wpsass.it-sefako.com/health
   systemctl status wpsass-provisioner.service wpsass-backup.timer
   ```

   Vérifier aussi `docker compose --env-file /etc/wpsass/platform.env -p wpsass ps`, les labels Traefik du conteneur web et la résolution HTTPS d'un sous-domaine client. Un `/health` réussi vérifie la plateforme, pas encore la capacité de créer un WordPress.

5. Créer le premier compte depuis l'interface, puis lui attribuer le rôle administrateur depuis une console PostgreSQL locale autorisée. Remplacer l'adresse de l'exemple par celle du compte créé :

   ```bash
   docker compose --env-file /etc/wpsass/platform.env -p wpsass exec -T db psql -U wpsass -d wpsass -c "UPDATE users SET is_admin = true WHERE email = 'admin@example.com';"
   ```

   Configurer ensuite les offres, FedaPay et éventuellement le SMTP depuis l'administration. Sans paramètres SMTP, l'inscription continue. Vérifier la connexion, la création d'un site jetable, son URL HTTPS, l'aperçu, Elementor, le quota Codex de l'admin et une sauvegarde/restauration de recette avant ouverture. Supprimer ensuite le site de recette depuis Wpsass pour retirer ses conteneurs et volumes.

**Mettre à jour cette installation** : vérifier d'abord qu'aucune construction Codex ou sauvegarde n'est active, puis exécuter `git pull --ff-only` dans `/opt/wpsass`, reconstruire le web avec `docker compose --env-file /etc/wpsass/platform.env -p wpsass up -d --build web`, et reconstruire `wpsass-agent:local` si `host/agent.Dockerfile` ou `host/review_site.py` change. Si `host/provisioner.py`, `host/reference_audit.py` ou une unité `host/*.service` change, suivre les étapes de redémarrage de [REPRISE_ADE.md](docs/REPRISE_ADE.md#déployer-une-modification). Vérifier ensuite `/health`, un vrai parcours client et la version des assets servis. Un push GitHub ne déploie pas automatiquement le VPS.

**Déplacer une instance existante** exige en plus PostgreSQL, le volume Docker `wpsass_uploads` des pièces jointes, tous les volumes Docker des tenants, `/var/lib/wpsass`, `/etc/wpsass/platform.env`, `/etc/wpsass/backup.key` et la même authentification Codex, avec arrêt des écritures pendant la copie. Le jeton du provisionneur doit rester identique : il sert aussi à chiffrer des données en base. Les archives restent actuellement sur le même hôte et il n'existe pas encore de restauration automatique complète de la plateforme sur un VPS neuf. Ne pas suivre la procédure d'instance vide pour déplacer des clients actifs sans un plan de migration et une restauration vérifiée.
