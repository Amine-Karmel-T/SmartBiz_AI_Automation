# Guide de test — SmartBiz V5.2

## 1. Démarrage propre

```powershell
Copy-Item .env.example .env
docker compose down -v --remove-orphans
docker compose up --build
```

Ouvrez `http://localhost:3000` puis faites `Ctrl + F5`.

## 2. Messagerie

1. Connectez-vous avec `agent / Demo1234!`.
2. Ouvrez **Messages**.
3. Sélectionnez une conversation.
4. Saisissez un message dans la zone du bas.
5. Cliquez sur **Envoyer** ou appuyez sur `Entrée`.

Résultat : le message apparaît immédiatement. L’état d’envoi est ensuite mis à jour par l’API. En cas d’échec, un message d’erreur et l’action **Réessayer** apparaissent.

## 3. Notifications

1. Cliquez sur la cloche.
2. Ouvrez une notification non lue.
3. Revenez au menu puis actualisez la page.

Résultat : cette notification reste lue. L’action **Tout marquer comme lu** ne modifie que les notifications du compte connecté.

## 4. Livraison prépayée

1. Agent : `agent / Demo1234!`.
2. Ouvrez **Livraisons** et relevez le code de `CMD-DEMO-0002`.
3. Livreur : `livreur / Demo1234!` dans un autre onglet.
4. Ouvrez **Mes livraisons**.
5. Cliquez sur **J’ai récupéré le colis**.
6. Cliquez sur **Commencer la livraison**.
7. Saisissez le code client puis confirmez.

Résultat : la mission et la commande passent au statut **Livrée**.

## 5. Paiement à la livraison

1. Connectez-vous avec `agent`.
2. Ouvrez **Livraisons** puis **Préparer une livraison**.
3. Choisissez une commande disponible.
4. Choisissez **Paiement à la livraison**.
5. Saisissez l’adresse et affectez le livreur.
6. Affichez le code client.
7. Avec le compte `livreur`, récupérez le colis, démarrez la livraison, saisissez le montant exact et le code.
8. Déclarez la remise à la caisse.
9. Avec le compte `caisse`, ouvrez **Remises livreurs** et confirmez le montant reçu.

Résultat : le paiement, le reçu et la commande sont clôturés après confirmation de la caisse.

## 6. Assistant bilingue

Exemples malagasy :

```text
Salama, mbola misy ve ilay imprimante Epson L3250?
```

```text
Volako mety amin'ny 5 millions d'ariary ve?
```

Exemple français :

```text
Acer Aspire 5, j'en veux 2 et j'ai 3 000 000 Ar.
```

Résultat : l’assistant répond dans la langue détectée et utilise le catalogue, les prix et le stock.

## 7. Tests automatisés

```bash
docker compose run --rm -e DB_ENGINE=sqlite backend python manage.py check
docker compose run --rm -e DB_ENGINE=sqlite backend python manage.py makemigrations --check --dry-run
docker compose run --rm -e DB_ENGINE=sqlite backend python manage.py test -v 2
```

```bash
cd frontend
npm ci
npm run typecheck
npm run build
```

Le test de navigateur se trouve dans `frontend/tests/e2e-smoke.mjs`. Il vérifie la messagerie sur ordinateur et téléphone, les notifications, les intégrations, les menus Agent/Caissier/Manager, les modes de paiement et la confirmation du livreur. Il nécessite que le backend et le frontend soient démarrés et que Chromium soit disponible.

## 8. Réinitialiser la démonstration

```powershell
docker compose down -v --remove-orphans
docker compose up --build
```

Cette commande efface le volume PostgreSQL du projet.
