# Dépendances

## Méthode recommandée

Installez uniquement **Docker Desktop**. Les images installent automatiquement Python, Node.js, PostgreSQL, Redis, Nginx et les bibliothèques.

## Versions principales

- Python 3.13 dans Docker ;
- Django 5.2 LTS ;
- Django REST Framework 3.16 ;
- PostgreSQL 16 ;
- Redis 7 ;
- Celery 5.6 ;
- React 19 ;
- TypeScript 5.9 ;
- Vite 8 ;
- Node.js 22.

## Sans Docker

### Backend

```powershell
cd backend
py -m venv .venv
.venv\Scripts\activate
py -m pip install -r requirements.txt
py manage.py migrate
py manage.py seed_demo
py manage.py runserver
```

Les paquets incluent Django, DRF, Simple JWT, psycopg, Celery, Redis, Requests, ReportLab, openpyxl, Pillow, drf-spectacular et Gunicorn.

### Frontend

```powershell
cd frontend
npm install
npm run dev
```

Les paquets incluent React, React Router, TanStack Query, Axios, Lucide React, React Hook Form, Recharts et Zod.
