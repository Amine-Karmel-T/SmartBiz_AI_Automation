# Correctif de construction npm

L'ancienne archive contenait une URL privée dans `frontend/package-lock.json` pour `playwright-core`.
Cette adresse n'est accessible que depuis l'environnement où le fichier de verrouillage a été généré.

Cette version :

- utilise l'URL publique `https://registry.npmjs.org/playwright-core/-/playwright-core-1.57.0.tgz` ;
- normalise automatiquement les anciennes URL Artifactory dans le Dockerfile ;
- supprime les éventuelles configurations proxy npm avant l'installation.

Démarrage :

```powershell
docker compose down --remove-orphans
docker builder prune -f
docker compose build --no-cache frontend
docker compose up --build
```
