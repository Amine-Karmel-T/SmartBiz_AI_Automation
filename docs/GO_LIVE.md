# Mise en ligne réelle — WhatsApp,  IA et paiement

Ce guide part du principe que PostgreSQL, Redis, le backend, Celery et le frontend fonctionnent déjà avec Docker Compose.

## 1. Utiliser une adresse HTTPS publique

Meta et le prestataire de paiement doivent joindre l’application depuis Internet. Le domaine public doit arriver sur le frontend Nginx, qui transmet automatiquement les routes `/api/` au backend.

Dans `.env` :

```env
PUBLIC_APP_URL=https://votre-domaine.example
ALLOWED_HOSTS=votre-domaine.example,localhost,127.0.0.1,backend
CORS_ALLOWED_ORIGINS=https://votre-domaine.example
DEBUG=0
ENABLE_DEMO_ENDPOINTS=0
```

Pour un essai temporaire depuis votre ordinateur, vous pouvez exposer le port `3000` avec un tunnel HTTPS. Le tunnel doit rester ouvert pendant l’essai.

## 2. Connecter le numéro WhatsApp de test

Renseignez les valeurs fournies par Meta :

```env
META_APP_SECRET=...(le code secret de whatsapp)
META_VERIFY_TOKEN=une-valeur-secrete-que-vous-choisissez
WHATSAPP_ACCESS_TOKEN=...
WHATSAPP_PHONE_NUMBER_ID=...
META_DEFAULT_COMPANY_SLUG=demo-madagascar
```

Dans la configuration Webhooks de l’application Meta :

```text
URL de rappel : https://votre-domaine.example/api/communications/webhooks/whatsapp/
Jeton de vérification : exactement la valeur de META_VERIFY_TOKEN
Champ à abonner : messages
```

Pour le numéro de test Meta, ajoutez votre téléphone comme destinataire autorisé dans l’espace WhatsApp de l’application. Envoyez ensuite un message depuis ce téléphone vers le numéro de test. Le parcours attendu est :

```text
Téléphone du client
→ webhook Meta signé
→ conversation créée ou retrouvée
→ détection malgache/français
→ réponse du vendeur IA
→ envoi par Celery vers WhatsApp
→ statuts envoyé, livré et lu mis à jour dans SmartBiz
```

Le service Celery doit rester démarré en production. Une reprise synchrone empêche un clic d’envoi de devenir inactif lors d’une panne ponctuelle du broker, mais Redis et Celery restent nécessaires pour absorber proprement le trafic réel.


## 4. Activer un vrai modèle IA

Le moteur `rules` fonctionne immédiatement et répond déjà en malgache ou en français à partir du catalogue réel. Pour une conversation plus souple, configurez un fournisseur compatible avec l’API `chat/completions` :

```env
AI_PROVIDER=openai_compatible
AI_API_KEY=...
AI_BASE_URL=https://adresse-api-du-fournisseur/v1
AI_MODEL=nom-du-modele
AI_TIMEOUT_SECONDS=20
AI_AUTO_PREPARE_PAYMENT=1
```

Même avec un modèle externe, le prix, le stock, la création de commande et le paiement restent contrôlés par Django. L’IA ne reçoit pas le droit de modifier directement la base de données.

## 5. Activer le paiement réel Papi

Dans `.env` :

```env
PAYMENT_PROVIDER=papi
PAYMENT_PUSH_MODE=production
PAYMENT_API_URL=https://app.papi.mg/dashboard/api/payment-links
PAYMENT_API_KEY=...
PAYMENT_TEST_MODE=1
PUBLIC_APP_URL=https://votre-domaine.example
```

Webhook à enregistrer chez le prestataire :

```text
https://votre-domaine.example/api/commerce/payment-webhooks/papi/
```

L’application prépare un lien de paiement hébergé et l’envoie dans la conversation après confirmation explicite de la commande, lorsque `AI_AUTO_PREPARE_PAYMENT=1`. Le paiement n’est validé qu’après réception du webhook correspondant avec la bonne référence, le bon jeton, le bon montant et la devise MGA.

Commencez en mode test. Passez `PAYMENT_TEST_MODE=0` seulement après validation du compte marchand et un essai complet avec le prestataire.

## 6. Vérifier les intégrations sans afficher les secrets

Depuis le conteneur backend :

```bash
docker compose exec backend python manage.py check_integrations --channel all
```

Pour faire échouer la commande lorsqu’un canal est incomplet :

```bash
docker compose exec backend python manage.py check_integrations --channel all --strict
```


## 7. Test réel depuis le téléphone

1. Démarrez `db`, `redis`, `backend`, `celery` et `frontend`.
2. Vérifiez que `PUBLIC_APP_URL` est réellement accessible en HTTPS.
3. Faites valider le webhook WhatsApp dans Meta.
4. Ajoutez votre téléphone aux destinataires du numéro de test.
5. Envoyez `Salama, mbola misy ve ilay Epson L3250 ?`.
6. Vérifiez qu’une conversation WhatsApp apparaît et que la réponse arrive sur le téléphone.
7. Envoyez ensuite une phrase française afin de confirmer le changement de langue.
8. Ouvrez la conversation dans SmartBiz : elle doit être marquée comme lue et Meta reçoit l’accusé de lecture.
9. Confirmez une commande, puis vérifiez le lien de paiement si Papi est configuré.

## 8. Sécurité avant production

- remplacez tout jeton temporaire WhatsApp par un jeton durable adapté à la production ;
- changez `SECRET_KEY`, `META_VERIFY_TOKEN` et `PAYMENT_WEBHOOK_SECRET` ;
- ne publiez jamais le fichier `.env` dans Git ;
- désactivez les endpoints de démonstration ;
- protégez la base PostgreSQL et sauvegardez-la ;
- surveillez les erreurs Celery et les échecs Meta depuis l’écran des conversations ;
- effectuez une transaction de faible montant avant d’accepter de vraies commandes.
