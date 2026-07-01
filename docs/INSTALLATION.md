# Installation

## Option recommandée : Docker Desktop

Aucun `venv`, `pip install`, `npm install` ou `npm run dev` n’est nécessaire avec Docker.

```powershell
Copy-Item .env.example .env
docker compose down -v --remove-orphans
docker compose up --build
```

Puis ouvrir `http://localhost:3000`.

## Installation manuelle sans Docker

### Prérequis

- Python 3.12 ou 3.13 ;
- Node.js 22.12 ou supérieur ;
- PostgreSQL 16 et Redis 7 pour une installation complète.

### Backend

```powershell
cd backend
py -m venv .venv
.venv\Scripts\activate
py -m pip install -r requirements.txt
$env:DB_ENGINE="sqlite"
py manage.py migrate
py manage.py seed_demo
py manage.py runserver
```

Sous Linux/macOS, remplacer l’activation par :

```bash
source .venv/bin/activate
export DB_ENGINE=sqlite
```

### Frontend

Dans un second terminal :

```bash
cd frontend
npm install
npm run dev
```

Ouvrir `http://localhost:5173`.
