# Configuration des intégrations externes

Les secrets restent exclusivement dans le backend et dans `.env`. Ils ne sont jamais intégrés au code React ni renvoyés par l’API.

## Résumé des URLs

| Service | URL publique à configurer |
|---|---|
| WhatsApp | `https://VOTRE-DOMAINE/api/communications/webhooks/whatsapp/` |
| Messenger | `https://VOTRE-DOMAINE/api/communications/webhooks/messenger/` |
| Papi | `https://VOTRE-DOMAINE/api/commerce/payment-webhooks/papi/` |

L’adresse `PUBLIC_APP_URL` ne doit pas se terminer par une barre oblique.

## WhatsApp Cloud API

```env
META_GRAPH_VERSION=v25.0
META_GRAPH_BASE_URL=https://graph.facebook.com
META_APP_SECRET=...
META_VERIFY_TOKEN=...
WHATSAPP_ACCESS_TOKEN=...
WHATSAPP_PHONE_NUMBER_ID=...
```

Le webhook vérifie `X-Hub-Signature-256`, refuse une signature invalide, ignore les doublons, crée la conversation puis place la réponse automatique dans Celery. Les statuts Meta mettent à jour les indicateurs envoyé, livré, lu ou échoué.

Une intégration `WHATSAPP` est créée par `seed_demo` lorsque les variables sont présentes. Elle peut aussi être gérée depuis **Paramètres → API et automatisations** : saisissez le Phone Number ID et le jeton, puis utilisez **Tester**. Le jeton enregistré reste masqué.

## Facebook Messenger

```env
META_APP_SECRET=...
META_VERIFY_TOKEN=...
MESSENGER_PAGE_ACCESS_TOKEN=...
MESSENGER_PAGE_ID=...
```

Les messages, pièces jointes, réponses rapides et postbacks sont acceptés. Les échos de la Page sont ignorés afin d’éviter une boucle. Les accusés de livraison et de lecture sont enregistrés dans la conversation.

Dans **Paramètres → API et automatisations**, saisissez le Facebook Page ID et le Page Access Token, enregistrez, puis utilisez **Abonner la Page**. La commande serveur équivalente est :

```bash
python manage.py check_integrations --channel messenger --subscribe-messenger --strict
```

## Assistant IA français–malgache

Le mode local ne nécessite aucune clé :

```env
AI_PROVIDER=rules
```

Il détecte la langue du client, utilise l’historique récent, consulte le catalogue et le stock, répond aux demandes de prix et prépare une commande après confirmation explicite.

Pour un modèle externe :

```env
AI_PROVIDER=openai_compatible
AI_API_KEY=...
AI_BASE_URL=https://votre-fournisseur.example/v1
AI_MODEL=...
AI_TIMEOUT_SECONDS=20
```

En cas d’indisponibilité du fournisseur externe, le moteur local reste disponible.

## Paiement Mobile Money via Papi

Démonstration :

```env
PAYMENT_PROVIDER=demo
PAYMENT_PUSH_MODE=demo
PAYMENT_TEST_MODE=1
```

Paiement réel ou bac à sable Papi :

```env
PAYMENT_PROVIDER=papi
PAYMENT_PUSH_MODE=production
PAYMENT_API_URL=https://app.papi.mg/dashboard/api/payment-links
PAYMENT_API_KEY=...
PAYMENT_TEST_MODE=1
AI_AUTO_PREPARE_PAYMENT=1
```

SmartBiz conserve la référence, le jeton de notification, le montant et le lien de paiement. La commande n’est marquée payée qu’après un webhook valide et idempotent. Aucun code secret Mobile Money n’est demandé au client.

## Diagnostic

```bash
python manage.py check_integrations --channel all
python manage.py check_integrations --channel whatsapp --strict
python manage.py check_integrations --channel messenger --subscribe-messenger --strict
```

Le détail du passage en production et le test depuis un téléphone sont dans `docs/GO_LIVE.md`.
