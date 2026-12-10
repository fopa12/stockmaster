"""Catalogue : création, tailles par catégorie, prix, droits."""


async def test_creer_mocassin_genere_les_sku_et_pointures_us(client, auth, category_id):
    r = await client.post("/api/products", headers=await auth("gerant"), json={
        "code": "akwa", "name": "Akwa", "category_id": category_id("Mocassins"),
        "cost_price": "48.00", "sale_price": "139.99", "sizes_eu": ["42", "41"],
    })
    assert r.status_code == 201
    p = r.json()
    assert [(v["sku"], v["size_us"]) for v in p["variants"]] == [("AKWA-41", "8"), ("AKWA-42", "9")]
    assert p["margin_percent"] == 65.7


async def test_ceinture_en_cm_triee_numeriquement(client, auth, category_id):
    r = await client.post("/api/products", headers=await auth("admin"), json={
        "code": "CEINT", "name": "Ceinture", "category_id": category_id("Ceintures"),
        "cost_price": "20", "sale_price": "69.99", "sizes_eu": ["100", "90", "95"],
    })
    assert r.status_code == 201
    assert [(v["size_eu"], v["size_us"]) for v in r.json()["variants"]] == [("90", "36"), ("95", "38"), ("100", "40")]


async def test_tailles_incoherentes_refusees(client, auth, category_id):
    h = await auth("admin")
    r = await client.post("/api/products", headers=h, json={
        "code": "C2", "name": "Ceinture", "category_id": category_id("Ceintures"),
        "cost_price": "20", "sale_price": "69.99", "sizes_eu": ["42"]})
    assert r.status_code == 400
    r = await client.post("/api/products", headers=h, json={
        "code": "PF", "name": "Portefeuille", "category_id": category_id("Portefeuilles & porte-cartes"),
        "cost_price": "15", "sale_price": "59.99", "sizes_eu": ["42"]})
    assert r.status_code == 400


async def test_taille_unique(client, auth, category_id):
    r = await client.post("/api/products", headers=await auth("admin"), json={
        "code": "SAC-AKWA", "name": "Sac Akwa", "category_id": category_id("Sacs de luxe"),
        "cost_price": "30", "sale_price": "189.99"})
    assert [v["sku"] for v in r.json()["variants"]] == ["SAC-AKWA-TU"]


async def test_prix_inferieur_au_cout_refuse(client, auth, category_id):
    r = await client.post("/api/products", headers=await auth("admin"), json={
        "code": "X", "name": "Perte", "category_id": category_id("Mocassins"),
        "cost_price": "80", "sale_price": "60", "sizes_eu": ["42"]})
    assert r.status_code == 422


async def test_code_en_double(client, auth, bonanjo, category_id):
    r = await client.post("/api/products", headers=await auth("admin"), json={
        "code": "bonanjo", "name": "Copie", "category_id": category_id("Mocassins"),
        "cost_price": "1", "sale_price": "2", "sizes_eu": ["42"]})
    assert r.status_code == 409


async def test_vendeur_ne_modifie_pas_les_prix(client, auth, bonanjo):
    r = await client.patch("/api/products/1", headers=await auth("vendeur"), json={"sale_price": "1.00"})
    assert r.status_code == 403


async def test_changement_de_categorie_incompatible(client, auth, bonanjo, category_id):
    h = await auth("admin")
    assert (await client.patch("/api/products/1", headers=h, json={"category_id": category_id("Ceintures")})).status_code == 400
    assert (await client.patch("/api/products/1", headers=h, json={"category_id": category_id("Sandales")})).status_code == 200


async def test_desactiver_ne_supprime_pas(client, auth, bonanjo):
    h = await auth("admin")
    assert (await client.delete("/api/products/1", headers=h)).status_code == 204
    assert (await client.get("/api/products", headers=h)).json()["total"] == 0
    assert (await client.get("/api/products/1", headers=h)).json()["is_active"] is False
