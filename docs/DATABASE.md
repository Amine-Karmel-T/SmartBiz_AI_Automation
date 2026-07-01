# Base de données SmartBiz V5

La version Docker utilise PostgreSQL 16 avec le projet Compose `smartbiz-ai-v5-delivery`.

Au démarrage, le backend exécute :

```text
python manage.py migrate
python manage.py seed_demo
```

Le script `seed_demo` est idempotent : il complète la démonstration sans remettre les stocks et les statuts à zéro à chaque lancement.

## Principales tables métier

- `accounts_company` : entreprises ;
- `accounts_user` : agent, caissier, manager et livreur ;
- `crm_customer` : clients ;
- `commerce_product` : catalogue et stock ;
- `commerce_order` et `commerce_orderitem` : commandes ;
- `commerce_invoice`, `commerce_payment` : factures et paiements ;
- `communications_conversation`, `communications_message` : WhatsApp et IA ;
- `deliveries_delivery` : mission, adresse, code client et statut ;
- `deliveries_deliveryevent` : chronologie et preuve ;
- `deliveries_cashremittance` : espèces collectées puis rapprochées ;
- `operations_notification` : cloche et liens vers les actions.

## Données préparées

- entreprise `TechNova Madagascar` ;
- quatre utilisateurs ;
- 25 produits informatiques illustrés ;
- commande `CMD-DEMO-0001` en attente de paiement ;
- commande `CMD-DEMO-0002` prépayée avec livraison affectée ;
- conversations WhatsApp ;
- notifications, dépenses et historique.

## Voir les tables PostgreSQL

```powershell
docker compose exec db psql -U smartbiz -d smartbiz
```

Puis :

```sql
\dt
\d deliveries_delivery
\d deliveries_cashremittance
```

## Sauvegarder

```powershell
docker compose exec -T db pg_dump -U smartbiz smartbiz > smartbiz_backup.sql
```

## Restaurer

```powershell
Get-Content smartbiz_backup.sql | docker compose exec -T db psql -U smartbiz -d smartbiz
```

## Réinitialiser la démonstration

```powershell
docker compose down -v --remove-orphans
docker compose up --build
```

Cette commande efface le volume PostgreSQL du projet V5.
