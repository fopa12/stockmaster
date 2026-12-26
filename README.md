<p align="center">
  <img src="frontend/public/logo.png" alt="Kamershoes" width="110">
</p>

<h1 align="center">StockMaster</h1>

<p align="center">
  <b>Gestion des stocks, des ventes et de la facturation pour une marque d'artisanat de cuir</b><br>
  <i>Inventory, sales and invoicing for a handcrafted leather goods brand</i>
</p>

<p align="center">
  <img alt="CI" src="https://github.com/fopa12/stockmaster/actions/workflows/ci.yml/badge.svg">
  <img alt="Python" src="https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white">
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-async-009688?logo=fastapi&logoColor=white">
  <img alt="PostgreSQL" src="https://img.shields.io/badge/PostgreSQL-16+-4169E1?logo=postgresql&logoColor=white">
  <img alt="React" src="https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black">
  <img alt="Tests" src="https://img.shields.io/badge/tests-79%20pytest-2e7d4f">
</p>

<p align="center"><a href="#english">English version below ↓</a></p>
<p align="center">
  <b>🌐 Démo en ligne / Live demo :</b> <a href="https://stockmaster-demo.vercel.app">stockmaster-demo.vercel.app</a><br>
  <sub>Données fictives, remises à zéro chaque nuit · un clic sur « Entrer comme Administrateur » · <i>Fictional data, one-click login</i></sub>
</p>
<p align="center">
  <b>🔒 Version en production / Production :</b> <a href="https://stockmaster-web-five.vercel.app">stockmaster-web-five.vercel.app</a><br>
  <sub>Utilisée pour le vrai stock de Kamershoes Canada, accès réservé · <i>Live business instance, restricted access</i></sub>
</p>

![Tableau de bord](docs/screenshots/02-tableau-de-bord.png)

---

## 🇫🇷 Présentation

**StockMaster** est le logiciel de gestion de **Kamershoes Canada**, une marque de mocassins, babouches, sandales, ceintures et maroquinerie **faits main à Douala (Cameroun)** et **expédiés depuis Winnipeg (Manitoba)**.

Il répond à un problème réel : suivre un stock réparti sur **deux continents**, vendre en boutique et en ligne sans jamais vendre une paire qui n'existe plus, facturer avec les **bonnes taxes de chaque province** et connaître le **bénéfice réel** de chaque modèle.

### Fonctionnalités

| Module | Ce qu'il fait |
|---|---|
| **Catalogue** | Modèles et variantes (une ligne de stock par taille). Trois systèmes de tailles selon la catégorie : pointures EU → US/CA, ceintures cm → pouces, taille unique. Marge calculée en direct. |
| **Stock multi-entrepôts** | Réceptions (atelier, fournisseurs), **transferts Douala → Winnipeg**, inventaires avec calcul automatique de l'écart, alertes de rupture, journal complet (qui, quoi, quand). |
| **Ventes et caisse** | Panier par taille, **taxes canadiennes en direct** (TPS, TVQ, TVP, TVH selon la province), remises réservées au gérant, annulation qui remet en stock. |
| **Factures PDF** | Bilingues FR/EN, avec logo, numérotation continue, mention « ANNULÉE » si besoin. |
| **Rapports** | Chiffre d'affaires HT, coût des marchandises, bénéfice brut, marge, rentabilité par produit, ventes par canal, **taxes perçues séparées** (à reverser), export Excel. |
| **Utilisateurs et rôles** | Admin, gérant, magasinier, vendeur. Chaque écran et chaque route de l'API respecte le rôle. Un vendeur ne voit ni les coûts ni les marges. |
| **Intégration boutique en ligne** | Chaque commande payée sur le site Kamershoes (Stripe) arrive dans StockMaster par un message **signé HMAC-SHA256**, devient une vente et retire le stock de Winnipeg ; en retour, chaque changement du stock de Winnipeg est renvoyé au site (signé lui aussi). Les articles inconnus attendent dans une file « à associer », puis se relancent en un clic. |

### Décisions techniques

- **Le stock ne peut jamais devenir négatif**, même si deux personnes vendent la dernière paire à la même seconde : verrouillage de ligne PostgreSQL (`SELECT … FOR UPDATE`), contraintes `CHECK` en base, verrouillage dans un ordre fixe pour éviter les interblocages. Un test le prouve avec deux requêtes simultanées.
- **Tout ou rien** : un transfert ou une vente de plusieurs lignes est une seule transaction. Si une ligne échoue, rien n'est enregistré.
- **Journal immuable** : le stock ne change que par un mouvement tracé (type, quantité, référence, auteur, date).
- **Bénéfice exact dans le temps** : le prix et le coût sont figés sur chaque ligne de vente au moment de la vente.
- **Argent en `Decimal`**, jamais en nombre à virgule flottante, arrondi comptable au cent.
- **Numérotation des factures sans trou** : le numéro n'est attribué qu'une fois toutes les vérifications passées.
- **Idempotence** : une même commande en ligne (`ATK-…`) ne peut pas être enregistrée deux fois, même envoyée plusieurs fois au même instant (`INSERT … ON CONFLICT` + verrou).
- **Intégration robuste entre deux applications** : messages signés HMAC-SHA256 et horodatés (anti-falsification, anti-rejeu), file des commandes à corriger avec relance, et la boutique ne bloque jamais un paiement si StockMaster est indisponible.
- **Journées comptées à l'heure de Winnipeg**, quel que soit le fuseau du serveur.
- **Sécurité** : mots de passe bcrypt, jetons JWT à durée limitée, compte désactivé bloqué immédiatement, messages de connexion qui ne révèlent pas quels comptes existent, secrets hors du code (`.env`), refus de démarrer en ligne sans clé secrète solide, **blocage après 5 échecs de connexion** en 15 minutes par compte (20 par adresse IP), compteur stocké en base pour fonctionner sur plusieurs serveurs.
- **Production et démonstration séparées** : le même code tourne en deux exemplaires, chacun avec sa propre base. La démo publique se remet à zéro chaque nuit (tâche planifiée Vercel protégée par un secret), ses comptes partagés ne peuvent pas être modifiés, et la remise à zéro refuse de s'exécuter sur une base qui n'est pas une base de démo.

### Architecture

```mermaid
flowchart LR
  U[Navigateur<br/>React 19 + Vite] -- "/api (JSON + JWT)" --> A[FastAPI<br/>async]
  A --> S[Services métier<br/>stock · taxes · factures]
  S --> D[(PostgreSQL<br/>SQLAlchemy 2 + Alembic)]
  K[Boutique Kamershoes<br/>FastAPI + Stripe] -- "commande payée<br/>(signée HMAC, horodatée)" --> A
  A -- "stock de Winnipeg<br/>(signé HMAC)" --> K
```

**Mise en ligne** (détails dans [`docs/DEPLOIEMENT.md`](docs/DEPLOIEMENT.md)) :

| | Interface | API | Base de données |
|---|---|---|---|
| **Production** | Vercel | Vercel, région Montréal | Supabase, `ca-central-1` |
| **Démo publique** | Vercel | Vercel, remise à zéro chaque nuit | Neon, `us-east-1` |

| Couche | Technologies |
|---|---|
| Backend | Python, FastAPI (asynchrone), SQLAlchemy 2, asyncpg, Alembic, Pydantic, PyJWT, bcrypt, fpdf2 |
| Base de données | PostgreSQL (verrous de ligne, contraintes, migrations versionnées) |
| Frontend | React 19, React Router, Recharts, Vite, CSS sur mesure (responsive) |
| Hébergement | Vercel (fonctions Python et site statique), Supabase et Neon (PostgreSQL managé) |
| Qualité | 79 tests pytest sur une vraie base PostgreSQL, intégration continue GitHub Actions |

### Captures d'écran

| | |
|---|---|
| ![Connexion](docs/screenshots/01-connexion.png) | ![Produits](docs/screenshots/03-produits.png) |
| ![Fiche produit](docs/screenshots/04-fiche-produit.png) | ![Transfert](docs/screenshots/05-transfert-douala-winnipeg.png) |
| ![Caisse et taxes](docs/screenshots/06-caisse-taxes.png) | ![Rapports](docs/screenshots/08-rapports.png) |
| ![Ventes](docs/screenshots/07-ventes.png) | ![Journal](docs/screenshots/09-journal.png) |

<p align="center"><img src="docs/screenshots/10-mobile.png" alt="Version mobile" width="260"></p>

### Installation

Prérequis : Python 3.12+, Node.js 20+, PostgreSQL 14+.

```bash
# 1. Base de données : créer deux bases vides, stockmaster et stockmaster_test

# 2. Backend
cd backend
python -m venv venv
venv\Scripts\activate            # Windows  (macOS/Linux : source venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env           # puis remplir le mot de passe et la clé secrète
alembic upgrade head             # crée les tables
python -m app.seed               # entrepôts et catégories
python -m app.create_admin       # premier compte administrateur
uvicorn app.main:app --reload    # API sur http://127.0.0.1:8000/docs

# 3. Frontend (second terminal)
cd frontend
npm install
npm run dev                      # application sur http://localhost:5173
```

### Tests

```bash
cd backend
pip install -r requirements-dev.txt
pytest -v
```

Les tests utilisent la base `stockmaster_test`, vidée avant chaque test. Par sécurité, ils refusent de démarrer si le nom de la base ne se termine pas par `_test`. Ils couvrent l'authentification, les droits par rôle, les tailles par catégorie, les transferts tout-ou-rien, la concurrence, les taxes des provinces, la numérotation, les annulations, les factures, les rapports et les protections de la démo publique, la limite des tentatives de connexion et l'intégration avec la boutique (signature, rejeu, doublons simultanés, articles à associer, reprise après rupture de stock).

### Feuille de route

- [x] Catalogue, stock multi-entrepôts, ventes, factures, rapports, rôles
- [x] Tests automatisés et intégration continue
- [x] Mise en ligne : production (Vercel + Supabase) et démo publique (Vercel + Neon)
- [x] Limite de tentatives de connexion
- [x] Connexion à la boutique en ligne Kamershoes (commandes payées signées, file à associer, relance, stock du site synchronisé automatiquement)
- [ ] Interface entièrement bilingue FR/EN

---

<a id="english"></a>

## 🇬🇧 Overview

**StockMaster** is the back-office software of **Kamershoes Canada**, a brand of loafers, babouches, sandals, belts and leather goods **handmade in Douala, Cameroon** and **shipped from Winnipeg, Manitoba**.

It solves a real business problem: tracking inventory split across **two continents**, selling in store and online without ever overselling, invoicing with the **correct sales tax for each province**, and knowing the **true profit** of every product.

### Features

| Module | What it does |
|---|---|
| **Catalogue** | Products and variants (one stock line per size). Three size systems by category: EU shoe sizes → US/CA, belts cm → inches, one size. Live margin calculation. |
| **Multi-warehouse inventory** | Receiving, **Douala → Winnipeg transfers**, stock counts with automatic variance, low-stock alerts, full audit trail (who, what, when). |
| **Sales / point of sale** | Per-size cart, **live Canadian sales tax** (GST, QST, PST, HST by province), manager-only discounts, cancellations that restock automatically. |
| **PDF invoices** | Bilingual FR/EN, branded, gap-free numbering, clearly marked "CANCELLED" when voided. |
| **Reports** | Net revenue, cost of goods sold, gross profit, margin, profitability per product, sales by channel, **taxes collected kept separate** (owed to government), Excel export. |
| **Users and roles** | Admin, manager, storekeeper, seller, enforced on every screen and every API route. Sellers never see costs or margins. |
| **E-commerce integration** | Every order paid on the Kamershoes store (Stripe) reaches StockMaster as an **HMAC-SHA256 signed** message, becomes a sale and decrements Winnipeg stock; in return, every Winnipeg stock change is pushed back to the store (signed too). Unknown items wait in a "to map" queue and are replayed in one click. |

### Engineering highlights

- **Stock can never go negative**, even when two people sell the last pair at the same second: PostgreSQL row locks (`SELECT … FOR UPDATE`), database `CHECK` constraints and a fixed lock order to prevent deadlocks, proven by a concurrency test.
- **All-or-nothing transactions** for multi-line transfers and sales.
- **Immutable movement ledger**: stock only changes through a recorded movement.
- **Historical accuracy**: price and cost are frozen on each sale line.
- **Money as `Decimal`** with accounting rounding, never floats.
- **Gap-free invoice numbers**, assigned only after every check passes.
- **Idempotency**: an online order (`ATK-…`) can never be recorded twice, even when sent several times at once (`INSERT … ON CONFLICT` + row lock).
- **Robust service-to-service integration**: signed, timestamped messages (tamper- and replay-proof), a reconciliation queue with replay, and the store never blocks a payment if StockMaster is down.
- **Business days in Winnipeg time**, whatever the server time zone.
- **Security**: bcrypt passwords, short-lived JWTs, deactivated accounts blocked instantly, non-enumerating login errors, secrets kept out of the code, refuses to start online without a strong secret key, **login lockout after 5 failures** in 15 minutes per account (20 per IP), counted in the database so it works across serverless instances.
- **Separate production and demo**: the same code runs as two instances with their own databases. The public demo resets every night (Vercel cron protected by a secret), its shared accounts can't be modified, and the reset refuses to run on a non-demo database.

### Stack

Python · FastAPI (async) · SQLAlchemy 2 · Alembic · PostgreSQL · Pydantic · React 19 · Vite · Recharts · pytest (79 tests) · GitHub Actions · Vercel · Supabase · Neon

| | Frontend | API | Database |
|---|---|---|---|
| **Production** | Vercel | Vercel, Montréal region | Supabase, `ca-central-1` |
| **Public demo** | Vercel | Vercel, nightly reset | Neon, `us-east-1` |

### Getting started

See the **Installation** and **Tests** sections above: the commands are the same.

### Roadmap

- [x] Catalogue, multi-warehouse inventory, sales, invoices, reports, roles
- [x] Automated tests and continuous integration
- [x] Deployment: production (Vercel + Supabase) and public demo (Vercel + Neon)
- [x] Login rate limiting
- [x] Integration with the Kamershoes online store (signed paid orders, mapping queue, replay, automatic store stock sync)
- [ ] Fully bilingual FR/EN interface

---

<p align="center">
  Conçu et développé par <b>Fopa-dev</b> · Designed and built by <b>Fopa-dev</b><br>
  <a href="https://github.com/fopa12">GitHub</a>
</p>
