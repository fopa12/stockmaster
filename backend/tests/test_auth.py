"""Connexion, jetons et droits par rôle."""


async def test_sans_connexion_tout_est_refuse(client):
    for path in ["/api/products", "/api/stock/movements", "/api/sales", "/api/dashboard"]:
        assert (await client.get(path)).status_code == 401


async def test_mauvais_mot_de_passe(client):
    r = await client.post("/api/auth/login", data={"username": "admin@test.ca", "password": "faux"})
    assert r.status_code == 401
    # Même message que pour un e-mail inconnu : on ne révèle pas quels comptes existent
    r2 = await client.post("/api/auth/login", data={"username": "inconnu@test.ca", "password": "faux"})
    assert r.json()["detail"] == r2.json()["detail"]


async def test_connexion_insensible_a_la_casse(client):
    r = await client.post("/api/auth/login", data={"username": "ADMIN@Test.ca", "password": "MotDePasse123"})
    assert r.status_code == 200


async def test_faux_jeton(client):
    r = await client.get("/api/products", headers={"Authorization": "Bearer abc.def.ghi"})
    assert r.status_code == 401


async def test_compte_desactive_bloque_immediatement(client, auth):
    headers = await auth("vendeur")  # connecté AVANT la désactivation
    users = (await client.get("/api/users", headers=await auth("admin"))).json()
    vendeur = next(u for u in users if u["email"] == "vendeur@test.ca")
    await client.patch(f"/api/users/{vendeur['id']}", headers=await auth("admin"), json={"is_active": False})
    assert (await client.get("/api/products", headers=headers)).status_code == 401


async def test_seul_admin_gere_les_comptes(client, auth):
    for role in ["gerant", "vendeur", "magasinier"]:
        assert (await client.get("/api/users", headers=await auth(role))).status_code == 403


async def test_admin_ne_peut_pas_se_retirer_ses_droits(client, auth):
    me = (await client.get("/api/auth/me", headers=await auth("admin"))).json()
    r = await client.patch(f"/api/users/{me['id']}", headers=await auth("admin"), json={"role": "seller"})
    assert r.status_code == 400


async def test_email_deja_utilise(client, auth):
    r = await client.post("/api/users", headers=await auth("admin"), json={
        "email": "Vendeur@test.ca", "full_name": "Autre", "password": "MotDePasse123"})
    assert r.status_code == 409


async def test_changer_son_mot_de_passe(client, auth):
    r = await client.post("/api/auth/me/password", headers=await auth("vendeur"),
                          json={"current_password": "MotDePasse123", "new_password": "Nouveau2026!"})
    assert r.status_code == 204
    r = await client.post("/api/auth/login", data={"username": "vendeur@test.ca", "password": "Nouveau2026!"})
    assert r.status_code == 200
