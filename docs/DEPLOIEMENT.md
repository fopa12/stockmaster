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

---

# Version de démonstration (pour les recruteurs)

La version ci-dessus sert au **vrai** stock de Kamershoes : elle n'a pas de compte public.
La démo est une **copie séparée** : sa propre base (Neon, gratuit), sa propre API et sa propre interface,
avec des données fictives **remises à zéro chaque nuit** et des boutons « Entrer comme… » sur l'écran de connexion.

| Élément | Hébergement | Projet |
|---|---|---|
| Base PostgreSQL | Neon | `stockmaster-demo` |
| API (mode démo) | Vercel | `stockmaster-demo-api` (dossier `backend`) |
| Interface | Vercel | `stockmaster-demo` (dossier `frontend`) |

## D1. Base Neon

1. neon.com → connexion avec GitHub → **New project** `stockmaster-demo`, région **AWS US East 1 (N. Virginia)**.
2. Bouton **Connect** : copie deux adresses dans le Bloc-notes :
   - **Connection pooling désactivé** (adresse « directe ») : pour ton ordinateur ;
   - **Connection pooling activé** (`-pooler` dans l'adresse) : pour Vercel.

Inutile de modifier ces adresses : StockMaster adapte lui-même `sslmode` et `channel_binding`.

## D2. Créer les tables et les données fictives

Dans `backend`, venv activé :

```powershell
$env:DATABASE_URL = "ADRESSE-NEON-DIRECTE"
$env:DEMO_MODE = "true"
alembic upgrade head
python -m app.demo
Remove-Item Env:DATABASE_URL, Env:DEMO_MODE
```

`python -m app.demo` **vide** la base avant de la remplir : il refuse de tourner sans `DEMO_MODE=true`.

## D3. API de démo sur Vercel

Nouveau projet depuis le dépôt `stockmaster` : nom `stockmaster-demo-api`, **Root Directory** `backend`. Variables :

| Nom | Valeur |
|---|---|
| `DATABASE_URL` | adresse Neon **avec pooling** |
| `SECRET_KEY` | une nouvelle clé (`python -c "import secrets; print(secrets.token_urlsafe(48))"`) |
| `DEMO_MODE` | `true` |
| `CRON_SECRET` | une autre clé générée de la même façon |

Région : laisse **Washington (iad1)**, proche de la base Neon.
Le fichier `backend/vercel.json` déclare la remise à zéro chaque nuit (`/api/demo/reset`) ; Vercel envoie `CRON_SECRET` à chaque appel.
(La même tâche existe aussi sur l'API réelle, mais elle y répond « introuvable » et ne fait rien.)

## D4. Interface de démo sur Vercel

Nouveau projet depuis le même dépôt : nom `stockmaster-demo`, **Root Directory** `frontend`. Une variable :

| Nom | Valeur |
|---|---|
| `VITE_API_URL` | `https://<adresse-de-stockmaster-demo-api>.vercel.app` |

## D5. Autoriser l'interface de démo à appeler l'API de démo

Dans le projet `stockmaster-demo-api` → Settings → Environment Variables, ajoute
`ALLOWED_ORIGINS` = `https://<adresse-de-stockmaster-demo>.vercel.app`, puis **Redeploy**.

## D6. Partager

C'est l'adresse de **l'interface de démo** qu'on met sur le CV, LinkedIn et le README, jamais celle de la version réelle.

---

# Intégration avec la boutique Kamershoes

Chaque commande **payée** sur Kamershoes est envoyée à StockMaster (production), qui enregistre la vente
« Kamershoes en ligne » et retire le stock de Winnipeg. **Dans l'autre sens**, chaque changement du stock de
Winnipeg (réception, transfert, inventaire, vente, annulation) est renvoyé au site, qui affiche alors ce
qui est vraiment en rayon.

## K1. Un secret partagé

Génère une clé : `python -c "import secrets; print(secrets.token_urlsafe(48))"`. La même valeur va des deux côtés.

| Projet Vercel | Variable | Valeur |
|---|---|---|
| API StockMaster (production) | `KAMERSHOES_WEBHOOK_SECRET` | la clé |
| API StockMaster (production) | `KAMERSHOES_API_URL` | `https://<api-kamershoes>.vercel.app` (sans `/` à la fin) |
| API Kamershoes | `STOCKMASTER_URL` | `https://<api-stockmaster>.vercel.app` |
| API Kamershoes | `STOCKMASTER_WEBHOOK_SECRET` | la même clé |

Puis **Redeploy** les deux API.

## K2. Associer les articles

Le site identifie chaque article par un numéro de variante (`#123`). À la première commande d'un article,
StockMaster ne le connaît pas : la commande apparaît dans **Kamershoes → À traiter**. Choisis le SKU
correspondant et clique sur **Associer et appliquer** : la vente est enregistrée, et les commandes suivantes
de cet article passeront toutes seules.

Une fois un article associé, StockMaster envoie tout de suite son stock de Winnipeg au site.

## K2 bis. Stock du site automatique

- Le stock d'un article **associé** est désormais piloté par StockMaster : une modification faite à la main
  dans l'espace Gestion du site sera remplacée au prochain mouvement de Winnipeg. Les arrivages se saisissent
  dans StockMaster (**Réception** à WPG, ou **Transfert** DLA → WPG).
- Le site reçoit la quantité **disponible** (stock − réservé), jamais un nombre négatif.
- Message signé avec le même secret, refusé après 5 minutes ; route du site : `POST /integrations/stockmaster/stock`.
- Si le site était injoignable au moment d'un mouvement (rare), l'opération de stock est quand même enregistrée.
  Bouton **↻ Synchroniser le stock du site** de l'écran **Kamershoes** : renvoie tout le stock de Winnipeg en une fois.
  À faire aussi après la première mise en service.
- La démo n'a pas `KAMERSHOES_API_URL` : elle n'envoie jamais rien au vrai site.

## K3. Si StockMaster était indisponible

La commande reste payée côté boutique (le paiement n'est jamais bloqué). Pour la renvoyer :
`POST /payments/admin/orders/{id}/sync-stockmaster` dans `/docs` de l'API Kamershoes. Aucun risque de doublon.

---

# Mot de passe oublié

| Qui a oublié ? | Que faire |
|---|---|
| Un employé (vendeur, magasinier, gérant) | Un administrateur ouvre **Utilisateurs**, clique sur le compte et choisit un nouveau mot de passe. |
| Un administrateur, s'il en reste un autre | L'autre administrateur fait la même chose dans **Utilisateurs**. |
| Le **seul** administrateur | Procédure de secours ci-dessous (accès à la base de données nécessaire). |

**Conseil :** crée un **deuxième compte administrateur** (une autre adresse e-mail à toi) et garde ses identifiants dans ton gestionnaire de mots de passe.

## Procédure de secours (production Supabase)

Depuis `backend`, dans PowerShell, avec l'environnement Python activé :

```powershell
$env:DATABASE_URL = '<adresse Supabase « Session pooler », port 5432>'
cls
python -m app.reset_password
Remove-Item Env:DATABASE_URL
```

Le script demande l'e-mail du compte puis le nouveau mot de passe (deux fois, sans l'afficher). Il réactive le
compte s'il était désactivé et lève le blocage dû aux échecs de connexion.
