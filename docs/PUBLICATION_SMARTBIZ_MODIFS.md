# SmartBiz — modifications demandées pour publication

## 1. Agent commercial : WhatsApp uniquement

- L'interface de messagerie affiche uniquement les conversations WhatsApp.
- La partie Messenger n'est plus visible dans le menu ni dans la messagerie agent.
- La page visible "API & automatisations" a été retirée du menu et des routes frontend.
- L'IA ne répond plus automatiquement aux clients.
- Un bouton **Suggestion IA** permet à l'agent de générer une réponse assistée en français ou en malagasy, puis de la modifier avant envoi.
- Les webhooks Messenger sont refusés côté backend : seul le canal WhatsApp est accepté.

## 2. Caisse : paiement mobile PAPI

Le flux de caisse utilise le backend pour créer une demande de paiement PAPI, sans exposer la clé API dans le frontend.

Variables à renseigner côté backend :

```env
PAYMENT_PROVIDER=papi
PAYMENT_API_URL=https://app.papi.mg/dashboard/api/payment-links
PAYMENT_API_KEY=votre_cle_api_papi
# ou bien :
PAPI_API_KEY=votre_cle_api_papi
PUBLIC_APP_URL=https://votre-domaine-public.com
PAYMENT_TEST_MODE=0
PAYMENT_PUSH_MODE=production
```

Fonctionnement prévu :

1. La caissière ouvre une commande en attente de paiement.
2. Elle choisit l'opérateur Mobile Money et entre le numéro du client.
3. Le backend crée une demande PAPI avec `payerPhone`, `amount`, `reference` et `notificationUrl`.
4. PAPI retourne un lien de paiement et un `notificationToken` stocké en base.
5. Le client valide le paiement sur son téléphone / l'interface PAPI.
6. PAPI appelle le webhook SmartBiz.
7. SmartBiz vérifie la référence, le token, le montant et la devise, puis marque la commande payée.

> Important : la clé PAPI reste côté backend. Il ne faut jamais la mettre dans React, GitHub public ou une interface visible.

## 3. Manager : réapprovisionnement produit

- Sur les produits à faible stock, un bouton **Recommander** apparaît.
- Le manager indique la quantité, le prix d'achat unitaire, la méthode et la référence.
- L'action crée automatiquement :
  - un mouvement de stock entrant ;
  - une dépense de catégorie **Réapprovisionnement stock** ;
  - une mise à jour du stock disponible.

## 4. Validation technique effectuée

Commandes validées :

```bash
cd backend && python3 manage.py check
cd backend && python3 manage.py test commerce communications --noinput
cd frontend && npm run typecheck
cd frontend && npm run build
```

Résultat : les contrôles passent.

## 5. Structure du paquet livré

Le paquet de publication contient le code source backend et frontend, les fichiers de configuration, les scripts, la documentation et le build frontend. Les dossiers/fichiers lourds ou locaux suivants sont exclus : `.git`, `.venv`, `node_modules`, `__pycache__`, base SQLite locale, logs locaux et exécutables temporaires.
