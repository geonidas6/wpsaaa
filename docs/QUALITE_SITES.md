# Qualité des sites générés

## Ce que le test « La maison des fleurs » a révélé

Le site possède un vrai WordPress, Elementor gratuit et WooCommerce. Les cinq produits de démonstration sont bien des produits WooCommerce en euros. Pourtant, l'aperçu est médiocre : thème WordPress de démarrage Ipsum, titre de page « Accueil » au-dessus du héros, menu automatique avec « Sample Page », deux liens « Boutique », pages de commande au milieu de la navigation, produits sans photos et pied de page « Designed with WordPress ».

Le brief demandait un site de fleurs magnifique. L'assistant a surtout validé que les données et widgets Elementor existaient. Sa vérification navigateur réouvrait un billet d'aperçu privé à usage unique dans plusieurs processus Chromium ; les pages suivantes répondaient « Aperçu privé ». Il n'a pas inspecté les captures avec sa vision avant de conclure. Le contrôle serveur vérifiait la présence des widgets et de WooCommerce, pas la qualité du menu, des images ou du rendu. Le statut `waiting_for_input` indiquait des informations commerciales manquantes, mais n'excusait pas les défauts visuels.

## Capacités déjà présentes

- WordPress, base, volumes et réseau distincts par site ; accès hôte limité au site autorisé.
- Codex CLI persistant par site, WP-CLI, installation d'extensions et thèmes du répertoire WordPress.
- Création de pages Elementor en widgets natifs éditables ; rejet des grands widgets HTML simulés.
- WooCommerce réel pour les demandes de commerce ; vérification de son activation et de ses pages système.
- Aperçu privé en direct, conversation et étapes de travail, pièces jointes, sauvegardes et accès WordPress du propriétaire.
- Vérifications techniques de base : structure Elementor, plugin requis, HTTPS après publication et source Git du site.

## Corrections introduites

1. **Point de départ propre.** Le provisionnement installe Hello Elementor et supprime le contenu de démonstration WordPress. Les pages Elementor utilisent un modèle pleine largeur qui conserve l'en-tête et le pied de page sans ajouter le titre générique du thème.
2. **Navigation.** Si le thème choisi ne possède pas de menu principal configuré, Wpsass en crée un avec l'accueil, la vraie boutique WooCommerce et les pages éditoriales. Il exclut Panier, Commande, Mon compte et Sample Page. Une ancienne page `/shop/` vide est mise en brouillon si une autre page est devenue la boutique WooCommerce.
3. **Contrôle du code du site.** Codex peut maintenant écrire un thème, un thème enfant ou une extension dans le dépôt source du site, puis les déployer avec `site_tool.py deploy-theme` ou `deploy-plugin`. Le pont vérifie le chemin, la taille et la syntaxe PHP avant installation. L'activation se fait ensuite par WP-CLI et le résultat est contrôlé dans le navigateur.
4. **Revue réelle.** Un navigateur Chromium garde la même session privée pour toutes les pages. Le rapport contient captures ordinateur et mobile, erreurs HTTP, images cassées, débordements, doublons du menu, pages de test ou vides, titres génériques, signature WordPress et absence de photos de produits.
5. **Correction avant réponse.** Wpsass relance le même fil Codex avec les défauts détectés. Pour un nouveau site, cette seconde passe a lieu même si les contrôles automatiques passent : Codex doit ouvrir les captures avec sa vision, critiquer le rendu et le corriger. Une revue finale encore en échec empêche de présenter le site comme abouti.

## Ce qui manque encore pour viser régulièrement un niveau agence

- **Visuels de marque et produits.** Wpsass accepte les fichiers du client, mais ne dispose pas encore d'un service intégré de génération d'images ni d'une photothèque avec droits vérifiables. Une boutique avec produits sans photos échoue désormais au contrôle ; le système doit acquérir des visuels légitimes ou demander les médias au propriétaire. Ne jamais présenter des photos génériques comme les vrais produits du client.
- **Jugement esthétique.** Les contrôles détectent des défauts objectifs, pas la valeur artistique d'une composition. La revue par Codex réduit le risque, sans garantir un résultat « waouh » à chaque projet. Il faudra mesurer des créations variées et améliorer les consignes, composants et modèles sur leurs échecs réels. Le choix du modèle Codex influence aussi le résultat.
- **Contenu exact.** Une refonte nécessite l'inventaire des pages, médias et faits source, puis une correspondance vérifiée avec le site livré. Les contenus absents ou protégés doivent être demandés. Pour un site neuf, coordonnées, tarifs, avis, engagements et mentions légales réels ne doivent pas être inventés. Les données fictives autorisées par le client doivent être clairement signalées.
- **Vente opérationnelle.** Un catalogue WooCommerce ne suffit pas : paiements, livraison, taxes, e-mails, conditions de vente et commandes tests nécessitent les vraies données du commerçant. Un site de démonstration doit rester annoncé comme tel tant que ce parcours n'est pas vérifié.
- **Recette avancée.** Ajouter contrôles automatiques d'accessibilité, de performance, de liens, de formulaires, de variations produits, du panier et de la commande ; suivre les résultats par site. Les modifications d'un site public demandent encore une zone de recette avant promotion pour éviter d'afficher un brouillon pendant le travail.

## Recette du prochain essai

Après suppression volontaire du site test actuel, recréer une boutique avec le même brief. Vérifier la page d'accueil et le catalogue à 1440, 390 et 320 px ; le menu ne doit contenir ni page de test ni doublon ; le thème et le pied de page doivent être propres à la marque ; les vrais produits WooCommerce de démonstration doivent posséder des images adaptées et être clairement désignés comme fictifs ; la navigation, les liens, le panier et les pages de contenu doivent être utilisables. Le site ne doit pas être annoncé comme une boutique commercialement prête sans configuration réelle du paiement et de la livraison.
