# SmartBiz AI Automation V5.2 — Messagerie, vente, paiement et livraison

Application web multi-entreprise pour une PME de matériel informatique, avec gestion en **Ariary malagasy (MGA)**.

Cette version corrige la messagerie, les actions qui semblaient cliquables sans fonctionner, la lecture des notifications et le parcours de confirmation du livreur. Elle ajoute aussi une interface de configuration pour WhatsApp Cloud API et Facebook Messenger, tout en conservant le design général du projet.

## Interfaces disponibles

| Rôle | Identifiant de démonstration | Fonction principale |
|---|---|---|
| Agent commercial | `agent` | Conversations, commandes, préparation et affectation des livraisons |
| Caissier | `caisse` | Encaissements, reçus et rapprochement des espèces |
| Manager financier | `manager` | Contrôle financier, stock et audit |
| Livreur | `livreur` | Missions, itinéraire, code client et contre-remboursement |

Mot de passe commun : `Demo1234!`

## Corrections principales de la V5.2

- boîte de réception responsive inspirée d’une messagerie moderne ;
- bouton d’envoi réellement relié à l’API, envoi optimiste et reprise en cas d’échec ;
- réponses automatiques en malagasy ou en français selon le message du client ;
- réception des webhooks WhatsApp et Messenger avec prévention des doublons ;
- statuts de message et erreurs visibles dans la conversation ;
- bascule entre réponse automatique et prise en charge humaine ;
- page de configuration Meta avec Phone Number ID, Page ID, jetons masqués, test et désactivation ;
- notifications marquées comme lues au clic, avec action « tout marquer comme lu » ;
- boutons du parcours livreur corrigés : récupération, départ, code client, confirmation et échec ;
- liens des notifications vérifiés avec ouverture de la commande, de la livraison, de la conversation ou de la remise concernée ;
- facture PDF professionnelle disponible en téléchargement et en mode impression ;
- notification contextuelle temporaire côté commerçant à la réception d’un nouveau message client ;
- nettoyage automatique des espaces et barres finales dans les paramètres d’API copiés depuis `.env` ;
- paiement à la livraison et remise d’espèces à la caisse ;
- paiement Papi préparé pour un usage réel dès que les identifiants sont fournis ;
- comportement de secours synchrone lorsque Redis/Celery n’est pas momentanément disponible.

## Démarrage avec Docker

Dans le dossier du projet :

```powershell
Copy-Item .env.example .env
docker compose down -v --remove-orphans
docker compose up --build
```

Ouvrir ensuite :

- application : `http://localhost:3000`
- API : `http://localhost:8000/api/`
- documentation API : `http://localhost:8000/api/docs/`

Après le premier démarrage :

```powershell
docker compose up
```

## Tester rapidement la messagerie interne

1. Connectez-vous avec `agent / Demo1234!`.
2. Ouvrez **Messages**.
3. Choisissez une conversation.
4. Saisissez un texte dans la zone située en bas.
5. Cliquez sur l’icône d’envoi ou appuyez sur `Entrée`.
6. Le message doit apparaître immédiatement. Une erreur éventuelle s’affiche dans la conversation avec un bouton **Réessayer**.

## Recevoir un vrai message depuis un téléphone

Le projet doit être accessible par une adresse **HTTPS publique**. Configurez ensuite le webhook et les identifiants Meta depuis **Paramètres → API et automatisations** ou dans `.env`.

Le parcours complet est décrit dans `docs/GO_LIVE.md`.

## Logique de livraison

### Commande prépayée

```text
Paiement confirmé
→ préparation et affectation
→ récupération par le livreur
→ départ en livraison
→ saisie du code communiqué par le client
→ livraison et commande clôturées
```

### Paiement à la livraison

```text
Préparation contre-remboursement
→ récupération et sortie du stock
→ remise du colis et encaissement
→ confirmation par code client
→ déclaration de remise des espèces
→ validation par la caisse
→ paiement et reçu clôturés
```

## Tests automatisés

Backend :

```bash
docker compose run --rm -e DB_ENGINE=sqlite backend python manage.py check
docker compose run --rm -e DB_ENGINE=sqlite backend python manage.py test -v 2
```

Frontend :

```bash
cd frontend
npm ci
npm run typecheck
npm run build
```

Le rapport détaillé se trouve dans `TEST_REPORT.md`.

## Données confidentielles

Le fichier `.env` peut contenir de vrais jetons. Ne le publiez pas, ne le placez pas dans un dépôt public et renouvelez les secrets après tout partage involontaire.
