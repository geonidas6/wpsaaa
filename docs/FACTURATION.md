# Facturation Wpsass

## Parcours en service

- À l'inscription, le compte reçoit un essai de sept jours. La durée des **futurs** essais et la limite de sites se règlent dans Administration → Facturation. Un changement de durée ne modifie pas rétroactivement les comptes existants ; l'admin peut ajuster un client depuis la liste Clients.
- À l'expiration, l'API bloque la création et les nouvelles demandes IA. Les sites et l'accès WordPress restent disponibles en attendant la décision de politique commerciale.
- L'admin crée et active des offres avec montant entier, devise ISO, durée en jours et limite de sites. Aucun prix fictif n'est préconfiguré.
- Le client choisit une offre. Le serveur crée une transaction FedaPay avec montant et référence de commande, et Checkout.js ouvre la transaction déjà créée. La fermeture du widget déclenche une vérification serveur ; elle ne vaut jamais preuve de paiement.
- Le serveur relit la transaction via l'API privée FedaPay et compare identifiant, montant, devise si fournie et référence si fournie. Seul `approved` ou `transferred` en mode **live** active une période. Une seconde vérification de la même transaction ne prolonge pas deux fois l'abonnement. Un paiement sandbox est enregistré `test_paid` sans crédit de production.
- Les renouvellements sont payés manuellement à chaque période. Aucun prélèvement automatique n'est déclaré ni déclenché. Si un client paie avant la fin de son essai ou de sa période active, la nouvelle période commence après cette date.
- Un remboursement signalé par l'API marque le paiement remboursé ; si c'est le dernier paiement de l'abonnement, son accès est désactivé. L'administrateur peut aussi accorder ou désactiver manuellement un abonnement, avec audit.

## Configuration opérateur

1. Dans Administration → Facturation, créer les offres et régler les limites. La capacité globale doit refléter la mémoire et le stockage réellement disponibles sur l'hôte.
2. Saisir la clé publique et la clé secrète du **même environnement** FedaPay. Le changement de sandbox à live exige les deux nouvelles clés. Les clés privées sont chiffrées en base avec une clé dérivée du secret privé de plateforme ; elles ne sont ni mises dans Git, ni renvoyées au navigateur. La rotation de ce secret de plateforme exige une procédure de migration des données chiffrées.
3. Dans le tableau de bord FedaPay, autoriser `wpsass.it-sefako.com` dans Applications pour Checkout.js.
4. Créer un webhook FedaPay vers `https://wpsass.it-sefako.com/api/billing/fedapay/webhook`, en HTTPS. Dans Wpsass, générer sa clé, la copier immédiatement et ajouter dans FedaPay l'en-tête personnalisé `X-Wpsass-Webhook-Key` avec cette valeur. Écouter `transaction.approved` et `transaction.updated` pour couvrir les changements de statut, dont les remboursements. La clé n'est affichée qu'à sa génération ; la renouveler invalide l'ancienne.
5. Tester en sandbox, puis refaire une recette live avec une vraie transaction avant l'ouverture commerciale. Les paiements sandbox n'activent pas d'abonnement réel.

Le webhook n'utilise pas ses données comme preuve directe : la clé d'en-tête limite les appels, puis le serveur vérifie la transaction avec la clé API privée. Les notifications FedaPay peuvent être répétées et sont traitées sans double crédit. Les liens de paiement et les clés secrètes ne sont pas inclus dans les messages Codex.

## Références officielles

- [Checkout.js, identifiant de transaction et autorisation de domaine](https://docs.fedapay.com/fr/introduction/checkoutjs)
- [Création et vérification des collectes](https://docs.fedapay.com/fr/integration-api/collects-management)
- [Webhooks, répétitions et en-têtes personnalisés](https://docs.fedapay.com/fr/integration-api/webhooks)
- [Clés API et environnements](https://docs.fedapay.com/fr/integration-api/api-manage)
