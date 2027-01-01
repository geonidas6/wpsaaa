# Contrat de recette de Wpsass

La recette porte sur la plateforme et sur de vrais sites WordPress isolés. Les tests unitaires ne certifient pas la publication ou la qualité visuelle. Les résultats doivent indiquer la version, l'URL, le site et ce qui a réellement été observé.

## Parcours plateforme

| Parcours | Résultat requis |
| --- | --- |
| Inscription, vérification, connexion, récupération | Compte fonctionnel ; lien expiré et mot de passe erroné rejetés ; pas d'énumération d'e-mails. |
| Création avec nom simple | Un slug réservé, un site, un job ; retour dans l'atelier sans attendre le chantier complet. |
| Même nom ou même requête répétée | Pas d'écrasement d'un site ni de doublon après retry réseau. |
| Deux comptes et deux sites | Isolation de toutes les routes, événements, aperçus, pièces, liens admin et ressources. |
| Fermeture et retour du navigateur | Conversation et événements repris dans l'ordre ; construction non perdue. |
| Texte et voix | Transcription modifiable, envoi identique au texte, messages ordonnés pendant l'exécution. |
| Question indispensable | Cause claire, réponse enregistrée, reprise du travail lié ; aucune clé fictive. |
| Arrêt, panne et timeout | État exact, pas de faux site livré, job récupérable et aucune ressource doublée. |

## Parcours WordPress

| Parcours | Résultat requis |
| --- | --- |
| Provisionnement | WordPress, base, volumes et réseau privés propres au site ; versions connues ; santé et WP-CLI accessibles au seul runner autorisé. |
| Traefik | Labels présents sur conteneur lancé, routeur Host exact, TLS valide, `proxy_net` seulement pour passerelle, aucun conflit avec ADE/autres sites. |
| Elementor gratuit | Pages et styles éditables depuis Elementor ; thème/header/footer cohérents ; CSS régénéré ; aucun widget Pro. |
| Site vitrine | Accueil, pages utiles, navigation, contact, médias licites, référencement de base ; liens/formulaires vérifiés. |
| Boutique | Produits, panier, commande, e-mails, devise, taxes/livraison renseignées ; paiement testé ou explicitement en attente de clés réelles. |
| Accès propriétaire WordPress | Ticket unique court, compte du bon site, refus d'un utilisateur d'un autre site, révocation. |
| Modification après livraison | Version publique stable pendant le travail ; demande appliquée, vérification du vrai site servi ; commandes WooCommerce conservées. |
| Sauvegarde/restauration | Création refusée pendant une modification IA ; archive chiffrée listée avec historique et rétention administrable ; restauration démontrée sur installation isolée, sans toucher à un autre site ni effacer des commandes récentes par erreur. |
| Suppression | Archive supprimée seule ; suppression d'un site jetable avec confirmation, volumes et archives retirés, site absent des listes et des accès propriétaire. |

## Revue de qualité

Pour chaque type de site représentatif, inspecter l'accueil, une page intérieure, le menu, les formulaires et les pages système dans un navigateur. Vérifier ordinateur et viewports mobiles réels ou émulés à 320, 393, 412 et 768 px : débordement horizontal, lisibilité, CTA, menu, images, contrastes, clavier et messages d'erreur. Examiner plusieurs captures du site final, pas seulement des métriques automatiques. Corriger la hiérarchie, les espacements, les images ou le texte qui donnent un rendu générique ou inachevé.

La revue examine aussi ce que le client n'a pas détaillé : pages et sections utiles au public, clarté des titres, cohérence du ton, absence de texte générique ou de faits inventés, finitions des pages intérieures et fonctionnement des liens. Vérifier que les animations donnent du relief sans gêner la lecture, restent fluides sur mobile et se réduisent avec `prefers-reduced-motion`. Pour une demande ciblée, vérifier la zone modifiée et ses composants partagés sans exiger une refonte involontaire du site. Le rapport `checks` doit nommer les pages, tailles, corrections et fonctions réellement contrôlées.

Recettes automatiques disponibles : `python3 scripts/probe_fresh_site.py` crée et détruit un WordPress isolé, installe un thème enfant CSS/JS, importe un raster original et un média HTTPS de source inventoriée via le pont Codex, refuse un ID absent de l'inventaire, puis examine l'aperçu privé ; `python3 scripts/probe_source_coverage.py` valide la correspondance des pages et du logo de refonte ; `python3 scripts/probe_package_deploy.py` teste les protections du déploiement des thèmes/extensions ; `docker compose --env-file /etc/wpsass/platform.env -p wpsass exec -T web python - < scripts/probe_quality_access.py` vérifie les droits sur les rapports, la sauvegarde préalable et l'invalidation après restauration ; `python3 scripts/qa_quality_view.py` vérifie l'affichage client/admin à 390 et 320 px. Ces tests ne remplacent pas la création complète par Codex avec des briefs variés.

Le contrôle de publication compare la révision attendue avec la page HTTPS et ses assets sans cache. Tester aussi la visite d'un navigateur qui a déjà reçu les anciens CSS/JS ; des URLs d'assets versionnées doivent porter les changements. L'agent ne déclare « terminé » que lorsque la version du site réellement servie correspond à celle vérifiée.

Pour une retouche d'un site public, la sauvegarde `pre_ai` est actuellement créée avant l'écriture. La version publique stable pendant le travail et la promotion ciblée sans perte de commandes restent des critères non satisfaits : ne pas considérer la sauvegarde comme une zone de recette.

## Sécurité et limites

Tester notamment injection d'instructions via URL de référence, SSRF, fichier téléversé malveillant, slug concurrent, accès intercomptes, ticket d'aperçu rejoué, ticket WordPress expiré, message pendant mutation, commande Codex trop longue, sortie contenant un secret et plugin WordPress défaillant. Vérifier que le modèle ne peut atteindre Docker, les secrets des autres sites ou les services privés. Les opérations de suppression sont propres au site ciblé et auditées.

## Contrôle final

Avant ouverture à des clients, exécuter les contrôles du dépôt réellement implémentés (lint, typage, tests API, frontend, build), la recette sur une plateforme publiée et au moins un site vitrine et une boutique isolés. Vérifier l'installation et le redémarrage du provisionneur hôte, l'authentification Codex, le DNS, le TLS, le stockage, la sauvegarde et le coût d'un chantier complet. Un composant manquant ou simulé est un échec de recette, pas une fonctionnalité livrée.
