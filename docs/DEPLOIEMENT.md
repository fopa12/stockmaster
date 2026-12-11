# Mise en ligne de StockMaster (Supabase + Vercel)

Même architecture que la boutique Kamershoes Canada :

| Élément | Hébergement | Projet |
|---|---|---|
| Base PostgreSQL | Supabase | nouveau projet `stockmaster` |
| API FastAPI | Vercel | `stockmaster-api` (dossier `backend`) |
| Interface React | Vercel | `stockmaster-web` (dossier `frontend`) |

L'interface appelle `/api/...` sur sa propre adresse, et Vercel transmet ces appels à l'API (fichier `frontend/vercel.json`). Il n'y a donc aucun réglage CORS à faire.

---

## 1. Base de données Supabase

1. supabase.com → **New project**, nommé `stockmaster`.
   - **Database password** : clique sur *Generate a password*, puis enregistre-le dans ton gestionnaire de mots de passe. Ne le colle nulle part ailleurs.
   - **Region** : *East US (North Virginia)*, la même région que l'API sur Vercel, pour que les requêtes soient rapides.
2. Une fois le projet prêt : bouton **Connect** en haut. Tu y trouves deux adresses :
   - **Session pooler** (port **5432**) : pour créer les tables depuis ton ordinateur ;
   - **Transaction pooler** (port **6543**) : pour l'API sur Vercel.

   Dans chaque adresse, remplace `[YOUR-PASSWORD]` par le mot de passe. S'il contient des caractères spéciaux (`@`, `#`, `/`…), utilise de préférence un mot de passe généré sans ces caractères.

## 2. Créer les tables depuis ton ordinateur

Dans `backend`, avec le venv activé (PowerShell). L'adresse **Session pooler** est utilisée seulement le temps de ces commandes :

```powershell
$env:DATABASE_URL = "COLLE-ICI-L-ADRESSE-SESSION-POOLER?ssl=require"
alembic upgrade head
python -m app.seed
python -m app.create_admin
Remove-Item Env:DATABASE_URL
```

Après la dernière ligne, ton ordinateur utilise de nouveau ta base locale (`.env`).

## 3. L'API sur Vercel

1. vercel.com → **Add New… → Project** → importe le dépôt `stockmaster`.
2. **Project Name** : `stockmaster-api`. **Root Directory** : `backend`. Vercel détecte FastAPI tout seul.
3. **Environment Variables** :

| Nom | Valeur |
|---|---|
| `DATABASE_URL` | adresse **Transaction pooler** (port 6543) suivie de `?ssl=require` |
| `SECRET_KEY` | une nouvelle clé : `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `COMPANY_ADDRESS` | `Winnipeg (Manitoba), Canada\|contact@kamershoes.ca` (facultatif) |

4. **Deploy**. Vérifie ensuite `https://<ton-api>.vercel.app/api/health` : la page doit afficher `{"status":"ok"}`.

## 4. L'interface sur Vercel

1. Dans `frontend/vercel.json`, remplace `ADRESSE-DE-TON-API` par l'adresse réelle de l'API (par ex. `stockmaster-api-xyz`), puis `git commit` et `git push`.
2. vercel.com → **Add New… → Project** → même dépôt `stockmaster`.
3. **Project Name** : `stockmaster-web`. **Root Directory** : `frontend`. Vercel détecte Vite tout seul.
4. **Deploy**, puis connecte-toi sur `https://<ton-interface>.vercel.app` avec le compte admin créé à l'étape 2.

## Bon à savoir

- **Base gratuite** : Supabase limite le plan gratuit à 2 projets actifs (Kamershoes + StockMaster) et met en pause un projet sans activité pendant une semaine. Avant un entretien, ouvre l'application ou le tableau de bord Supabase pour réveiller la base (bouton *Resume project* si elle est en pause).
- **Chaque `git push`** sur `main` redéploie l'API et l'interface automatiquement. En parallèle, la CI GitHub relance les 40 tests : vérifie qu'elle reste verte.
- **Secrets** : ils vivent uniquement dans le `.env` local et dans les variables Vercel. Jamais dans le code ni dans un message.
