# Reprise de Wpsass par ADE

## Emplacement et frontière

- Code produit : dépôt Git indépendant `/opt/wpsass`.
- Aucun changement dans `/opt/ade` ou son workspace Wpsass.
- ADE ne suit pas ce dépôt automatiquement. Importer le dépôt Git Wpsass dans ADE avant de lui demander de poursuivre. Ne pas copier les secrets, volumes WordPress ou données clients dans son workspace.
- Un bundle Git complet est préparé dans `/opt/wpsass-handoff.bundle`. Après chaque nouveau commit, le régénérer avec `git bundle create /opt/wpsass-handoff.bundle --all` depuis `/opt/wpsass`.
- Lire `AGENTS.md`, `README.md` et les documents de conception du dossier `docs/` avant toute modification.

## Composants en service sur cet hôte

| Composant | Emplacement / commande | État vérifié |
| --- | --- | --- |
| Plateforme FastAPI et PostgreSQL | `docker compose --env-file /etc/wpsass/platform.env -p wpsass ps` | HTTPS et `/health` répondent. |
| Provisionneur hôte | `systemctl status wpsass-provisioner` | Service actif ; socket privé `/run/wpsass/tools.sock`. |
| Sauvegarde quotidienne | `systemctl status wpsass-backup.timer` | Timer actif ; archives AES-GCM vérifiées de la plateforme et des tenants dans `/var/lib/wpsass/backups`. |
| WordPress clients | Projets Compose `wpsass-site-<12 premiers caractères de l'UUID>` | Deux sites de recette isolés, dont un site éditorial publié. |
| Codex CLI | Binaire local de l'hôte, monté en lecture seule dans un runner par site | Construction réelle d'Elementor et reprises par ID de fil. |

Les variables privées de la plateforme vivent dans `/etc/wpsass/platform.env` (mode 600). Les secrets de chaque site vivent dans `/var/lib/wpsass/sites/<id>/tenant.env` (mode 600). La clé des sauvegardes vit dans `/etc/wpsass/backup.key` (mode 600). Les authentifications Codex utilisées par les runners sont copiées dans `/var/lib/wpsass/codex/<id>` ; celle de lecture du quota dans `/var/lib/wpsass/codex-usage-home` (modes privés). Ces fichiers ne vont ni dans Git ni dans les prompts.

## Parcours vérifiés

- Page publique Wpsass et API de santé servies avec certificat valide.
- Inscription, connexion et création de deux sites depuis l'API ; le second compte obtient 404 sur six routes du premier site.
- Provisionnement WordPress, MariaDB et Elementor gratuit ; réseaux, volumes et labels Traefik propres à chaque tenant.
- Site de recette éditorial `carnet-des-jardins-imaginaires.it-sefako.com` : accueil et À propos Elementor, trois récits, illustrations générées pour ce site, HTTPS valide, liens et rendus 320/390/768/1440 px contrôlés. Ticket WordPress propriétaire testé ; relecture refusée.
- Site de recette floral `atelier-test-wpsass.it-sefako.com` : pages Elementor visibles ; état `waiting_for_input` car coordonnées et formulaire réel manquent.
- Aperçu privé du site floral : page et ressources `wp-content` publiques refusées (403) ; propriétaire admis avec ticket temporaire à usage unique et cookie d'aperçu. L'accès WordPress propriétaire reste fonctionnel.
- Studio revu : aperçu occupant toute la zone disponible, assistant dans un tiroir latéral sur ordinateur et une feuille sur mobile. Les identifiants WordPress initiaux sont révélés au propriétaire sur action explicite ; leur copie chiffrée est en PostgreSQL, le secret d'installation reste dans le tenant privé, et la réponse API est sans cache. La vue a été contrôlée dans Chromium aux tailles 1440 et 390 px.
- Job expiré repris une seule fois après perte de lease ; vérification HTTPS séparée du passage Codex. Les sources générées par site sont commitées dans leur dépôt Git privé, et l'empreinte du dernier commit est conservée dans PostgreSQL Wpsass.
- Deux archives de tenants et une archive PostgreSQL centrale chiffrées créées ; intégrité relue et altération volontaire rejetée. Timer quotidien actif. Les archives de sites ont une rétention configurable (sept par défaut) ; celles de la plateforme conservent sept versions.
- Page de gestion par site : archives disponibles, historique des tâches, restauration, suppression d'une archive et suppression définitive du site avec confirmation. Bouton de sauvegarde animé dans le studio. Sauvegarde refusée pendant une tâche IA, y compris via le timer qui enfile désormais un job. Une archive manuelle a été créée puis supprimée sur le site de recette ; l'archive automatique précédente reste disponible. Restauration réelle vérifiée sur un WordPress jetable isolé : page modifiée puis retrouvée après retour à l'archive. La suppression d'un site jetable et l'isolation intercomptes ont été vérifiées. Les sites de recette existants n'ont pas été restaurés.
- Sélection directe dans l'aperçu WordPress : un script du mu-plugin identifie le widget Elementor et envoie sa page, son sélecteur et son identifiant au studio via `postMessage` avec contrôle de l'origine et de l'iframe. Jusqu'à cinq consignes sont préparées dans le tiroir et transmises dans un seul message à la conversation Codex du site. Le texte provenant du site est explicitement traité comme donnée non fiable dans le prompt. Le pont a été installé sur les deux tenants existants et la sélection a été testée dans Chromium à 1440, 390 et 320 px, y compris sur l'aperçu privé ; l'application effective d'une consigne par Codex n'a pas encore été testée de bout en bout.
- « Mon profil » permet aux clients et admins de modifier nom, e-mail, téléphone et mot de passe après saisie du mot de passe actuel ; les autres sessions sont révoquées au changement de mot de passe. L'édition est refusée pendant une impersonation. Le provisionneur lit `account/rateLimits/read` avec l'authentification Codex privée de l'hôte et transmet seulement les fenêtres normalisées à PostgreSQL ; l'admin voit le quota restant et les dates de réinitialisation. La lecture a été vérifiée sur l'hôte, ainsi que l'isolation admin/client et les mutations du profil sur des comptes jetables. Le README contient la procédure d'installation d'une instance vide sur un autre VPS et la frontière d'une migration de clients existants.
- Correction du sélecteur sur le site éditorial : son contenu est rendu dans un grand widget HTML Elementor, que l'ancien `closest(.elementor-widget)` sélectionnait entièrement. Le pont enregistre maintenant l'élément HTML précis et un sélecteur descendant stable, avec l'identifiant Elementor séparé. Tests navigateur : contour de même taille que le titre `h1`, sélection exacte du titre et d'un paragraphe, aperçu privé, largeurs 1440/390/320 px.
- Administration initiale publiée : vue clients/sites/tâches/audit, compte administrateur créé hors dépôt, impersonation réversible, suspension/réactivation vérifiées, accès admin refusé à un compte client. Les actions d'impersonation et les mutations de site sous impersonation sont journalisées. L'arrêt et le redémarrage d'un site ont été testés sans perte de volumes ; une course au démarrage de MariaDB a été corrigée puis la tâche échouée reprise.
- Essai de sept jours à l'inscription, date visible sur le tableau de bord et dans « Abonnement ». Une fois expiré, l'API refuse une nouvelle création ou modification IA (402), tout en conservant la lecture des sites et l'accès WordPress. L'administrateur règle la durée des futurs essais, les limites de sites et les offres ; il peut prolonger un essai, attribuer ou désactiver un abonnement. La limite globale est réglable, avec trois sites par défaut sur cet hôte.
- Intégration FedaPay : création de transaction côté serveur, Checkout.js sur l'offre choisie, relecture du statut et du montant auprès de l'API FedaPay, webhook protégé par secret et relecture serveur, activation idempotente et historique client/admin. Les clés sont chiffrées en base et non renvoyées à l'interface. Les paiements sandbox portent l'état `test_paid` sans créditer l'abonnement. Sans clés et sans offre configurée, le parcours de paiement reste désactivé. Les tests de contrat locaux ont vérifié l'essai, les accès admin/client, le manque de clés, le grant manuel, l'idempotence et l'isolation sandbox ; aucun paiement FedaPay réel n'a été exécuté.
- L'atelier affiche « Accès direct à WordPress » : un ticket propriétaire de 60 secondes ouvre `wp-admin` sans formulaire. Le ticket et son refus à la relecture avaient déjà été testés sur les deux sites de recette. Le rendu mobile de l'atelier et de la facturation a été contrôlé dans Chromium à 320/390/1440 px.
- SMTP de la plateforme configurable dans Administration → E-mails : hôte, port, STARTTLS/SSL, utilisateur, mot de passe chiffré et adresse expéditrice. Quand il est actif, une nouvelle inscription reçoit un lien de vérification à usage unique et ne peut créer un site avant vérification ; le client peut redemander un lien. La récupération de mot de passe envoie un lien à usage unique, révoque les sessions existantes et ne révèle pas si l'adresse possède un compte. Sans SMTP, l'inscription et l'essai continuent sans exigence de vérification ; la récupération par e-mail indique son indisponibilité. Un admin peut vérifier manuellement un client, avec audit. Les flux ont été testés avec un transport SMTP simulé, pas avec un serveur réel.

## Fonctions à terminer avant ouverture générale

1. Renseigner un SMTP réel pour les e-mails de compte Wpsass et tester l'envoi depuis Administration → E-mails. Les paramètres SMTP des **sites WordPress clients** restent à fournir par chaque propriétaire dans WordPress ; le parcours sécurisé de saisie depuis Wpsass n'est pas encore implémenté. L'IA poursuit le site si ces paramètres manquent et n'annonce pas les e-mails opérationnels. Clarifier si un parcours Wpsass distinct est souhaité pour les SMTP clients.
2. Renseigner les offres et tarifs réels, la devise et les limites dans l'administration, puis les clés FedaPay live. Autoriser `wpsass.it-sefako.com` dans Applications FedaPay et configurer le webhook HTTPS avec l'en-tête personnalisé généré par Wpsass. Tester un vrai paiement, son retour, le webhook, un échec et un remboursement avant ouverture. Le renouvellement est manuel tant qu'une méthode récurrente n'est pas décidée et vérifiée. Fixer la politique de pause ou de maintien des sites à l'expiration. Ajouter quotas de coût IA et capacité serveur avant de relever la limite globale.
3. Préparation isolée des révisions après publication. Les modifications d'un site déjà public sont actuellement visibles pendant le travail ; il faut une zone de recette et une promotion ciblée sans écraser les commandes WooCommerce.
4. Copier les sauvegardes hors hôte et automatiser leur vérification de restauration. La restauration complète est actuellement refusée pour un site avec WooCommerce actif afin de protéger les commandes récentes ; concevoir une restauration ciblée ou une opération encadrée pour ces boutiques.
5. Parcours WooCommerce de bout en bout, intégrations de paiement, e-mails, taxes et livraison selon données réelles.
6. Téléversement des médias du client, transcription vocale indépendante du navigateur, contrôle qualité automatique complet, console opérateur, limites de stockage et supervision.
7. Versions d'images épinglées, migrations SQL versionnées, tests de charge et de sécurité avant montée en capacité.
8. Administration complète : la facturation, les offres, l'essai, les abonnements et la limite d'archives par site sont pilotables ; la restauration client et la suppression de site sont disponibles. L'export des données, la supervision et la gestion approfondie des incidents restent à livrer.

Le contrôle de publication actuel vérifie l'accueil Elementor, puis le HTTPS et le HTML servi. Il ne prouve pas automatiquement toutes les fonctions métier du site. Codex doit retourner `waiting_for_input` quand une donnée essentielle manque.

## Déployer une modification

1. Modifier et tester uniquement `/opt/wpsass`.
2. Reconstruire la plateforme : `docker compose --env-file /etc/wpsass/platform.env -p wpsass up -d --build web`.
3. Si `host/provisioner.py` change, redémarrer `wpsass-provisioner.service` après avoir vérifié qu'aucun job Codex n'est actif. Si le service est interrompu, les jobs expirés sont repris ; les nouveaux runners portent un nom `wpsass-agent-<job>`.
4. Si les unités systemd changent, réinstaller leurs fichiers depuis `host/` puis `systemctl daemon-reload` et redémarrer l'unité concernée.
5. Vérifier `/health`, le certificat, les labels réellement lancés, les jobs en base, le rendu du site et la version des assets servis. Une réponse HTTP 200 seule ne suffit pas.

Les commandes d'exploitation détaillées et les critères de recette se trouvent dans `docs/EXPLOITATION.md` et `docs/RECETTE.md`.
