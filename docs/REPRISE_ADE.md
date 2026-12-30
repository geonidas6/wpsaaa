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

Les variables privées de la plateforme vivent dans `/etc/wpsass/platform.env` (mode 600). Les secrets de chaque site vivent dans `/var/lib/wpsass/sites/<id>/tenant.env` (mode 600). La clé des sauvegardes vit dans `/etc/wpsass/backup.key` (mode 600). Les authentifications Codex utilisées par les runners sont copiées dans `/var/lib/wpsass/codex/<id>` (mode privé). Ces fichiers ne vont ni dans Git ni dans les prompts.

## Parcours vérifiés

- Page publique Wpsass et API de santé servies avec certificat valide.
- Inscription, connexion et création de deux sites depuis l'API ; le second compte obtient 404 sur six routes du premier site.
- Provisionnement WordPress, MariaDB et Elementor gratuit ; réseaux, volumes et labels Traefik propres à chaque tenant.
- Site de recette éditorial `carnet-des-jardins-imaginaires.it-sefako.com` : accueil et À propos Elementor, trois récits, illustrations générées pour ce site, HTTPS valide, liens et rendus 320/390/768/1440 px contrôlés. Ticket WordPress propriétaire testé ; relecture refusée.
- Site de recette floral `atelier-test-wpsass.it-sefako.com` : pages Elementor visibles ; état `waiting_for_input` car coordonnées et formulaire réel manquent.
- Aperçu privé du site floral : page et ressources `wp-content` publiques refusées (403) ; propriétaire admis avec ticket temporaire à usage unique et cookie d'aperçu. L'accès WordPress propriétaire reste fonctionnel.
- Studio revu : aperçu occupant toute la zone disponible, assistant dans un tiroir latéral sur ordinateur et une feuille sur mobile. Les identifiants WordPress initiaux sont révélés au propriétaire sur action explicite ; leur copie chiffrée est en PostgreSQL, le secret d'installation reste dans le tenant privé, et la réponse API est sans cache. La vue a été contrôlée dans Chromium aux tailles 1440 et 390 px.
- Job expiré repris une seule fois après perte de lease ; vérification HTTPS séparée du passage Codex. Les sources générées par site sont commitées dans leur dépôt Git privé, et l'empreinte du dernier commit est conservée dans PostgreSQL Wpsass.
- Deux archives de tenants et une archive PostgreSQL centrale chiffrées créées ; intégrité relue et altération volontaire rejetée. Timer quotidien avec sept versions par composant.
- Administration initiale publiée : vue clients/sites/tâches/audit, compte administrateur créé hors dépôt, impersonation réversible, suspension/réactivation vérifiées, accès admin refusé à un compte client. Les actions d'impersonation et les mutations de site sous impersonation sont journalisées. L'arrêt et le redémarrage d'un site ont été testés sans perte de volumes ; une course au démarrage de MariaDB a été corrigée puis la tâche échouée reprise.

## Fonctions à terminer avant ouverture générale

1. Vérification des adresses e-mail et récupération de compte. Les paramètres SMTP doivent pouvoir être fournis par l'utilisateur concerné, sans bloquer la progression s'ils manquent ; la portée exacte (plateforme, site client ou les deux) est à confirmer.
2. Essai gratuit puis abonnements et contrôle des coûts IA. La durée d'essai, les prix et le prestataire de paiement sont en attente de décision ; aucun paiement réel n'est simulé. La capacité de création est limitée à trois sites sur cet hôte.
3. Préparation isolée des révisions après publication. Les modifications d'un site déjà public sont actuellement visibles pendant le travail ; il faut une zone de recette et une promotion ciblée sans écraser les commandes WooCommerce.
4. Sauvegardes hors hôte et restauration testée, notamment sans écraser des commandes WooCommerce récentes.
5. Parcours WooCommerce de bout en bout, intégrations de paiement, e-mails, taxes et livraison selon données réelles.
6. Téléversement des médias du client, transcription vocale indépendante du navigateur, contrôle qualité automatique complet, console opérateur, limites de stockage et supervision.
7. Versions d'images épinglées, migrations SQL versionnées, tests de charge et de sécurité avant montée en capacité.
8. Administration complète : plans et abonnements, suppression/export, sauvegarde/restauration, supervision et gestion des incidents. La vue actuelle couvre les clients, les sites, l'audit, l'impersonation et l'arrêt/redémarrage ; elle ne couvre pas encore toutes ces opérations.

Le contrôle de publication actuel vérifie l'accueil Elementor, puis le HTTPS et le HTML servi. Il ne prouve pas automatiquement toutes les fonctions métier du site. Codex doit retourner `waiting_for_input` quand une donnée essentielle manque.

## Déployer une modification

1. Modifier et tester uniquement `/opt/wpsass`.
2. Reconstruire la plateforme : `docker compose --env-file /etc/wpsass/platform.env -p wpsass up -d --build web`.
3. Si `host/provisioner.py` change, redémarrer `wpsass-provisioner.service` après avoir vérifié qu'aucun job Codex n'est actif. Si le service est interrompu, les jobs expirés sont repris ; les nouveaux runners portent un nom `wpsass-agent-<job>`.
4. Si les unités systemd changent, réinstaller leurs fichiers depuis `host/` puis `systemctl daemon-reload` et redémarrer l'unité concernée.
5. Vérifier `/health`, le certificat, les labels réellement lancés, les jobs en base, le rendu du site et la version des assets servis. Une réponse HTTP 200 seule ne suffit pas.

Les commandes d'exploitation détaillées et les critères de recette se trouvent dans `docs/EXPLOITATION.md` et `docs/RECETTE.md`.
