"""Limite des tentatives de connexion : 5 échecs par e-mail, 20 par adresse IP, sur 15 minutes."""
from datetime import timedelta

from sqlalchemy import update

from app.database import SessionLocal
from app.models import LoginAttempt
from tests.conftest import PASSWORD


async def login(client, email, password, ip="203.0.113.10"):
    return await client.post("/api/auth/login", data={"username": email, "password": password},
                              headers={"X-Forwarded-For": ip})


async def test_cinq_echecs_bloquent_le_compte(client):
    for _ in range(5):
        assert (await login(client, "vendeur@test.ca", "faux")).status_code == 401
    r = await login(client, "vendeur@test.ca", PASSWORD)          # même le bon mot de passe est refusé
    assert r.status_code == 429
    assert "Réessaie dans 15 minutes" in r.json()["detail"]
    assert r.headers["Retry-After"] == "900"


async def test_le_blocage_ne_touche_que_ce_compte(client):
    for _ in range(5):
        await login(client, "vendeur@test.ca", "faux")
    assert (await login(client, "gerant@test.ca", PASSWORD, ip="198.51.100.7")).status_code == 200


async def test_une_connexion_reussie_remet_le_compteur_a_zero(client):
    for _ in range(4):
        await login(client, "vendeur@test.ca", "faux")
    assert (await login(client, "vendeur@test.ca", PASSWORD)).status_code == 200
    for _ in range(4):
        assert (await login(client, "vendeur@test.ca", "faux")).status_code == 401
    assert (await login(client, "vendeur@test.ca", PASSWORD)).status_code == 200


async def test_majuscules_et_espaces_comptent_pour_le_meme_compte(client):
    for variant in ["Vendeur@test.ca", " VENDEUR@TEST.CA", "vendeur@Test.ca ", "vendeur@test.ca", "VenDeur@test.ca"]:
        await login(client, variant, "faux")
    assert (await login(client, "vendeur@test.ca", PASSWORD)).status_code == 429


async def test_vingt_echecs_bloquent_l_adresse_ip(client):
    for i in range(20):                                           # 20 e-mails différents, même IP
        await login(client, f"inconnu{i}@test.ca", "faux", ip="192.0.2.99")
    assert (await login(client, "admin@test.ca", PASSWORD, ip="192.0.2.99")).status_code == 429
    assert (await login(client, "admin@test.ca", PASSWORD, ip="192.0.2.100")).status_code == 200


async def test_deblocage_apres_quinze_minutes(client):
    for _ in range(5):
        await login(client, "vendeur@test.ca", "faux")
    async with SessionLocal() as s:                               # on « avance l'horloge » de 16 minutes
        await s.execute(update(LoginAttempt).values(created_at=LoginAttempt.created_at - timedelta(minutes=16)))
        await s.commit()
    assert (await login(client, "vendeur@test.ca", PASSWORD)).status_code == 200


async def test_e_mail_inconnu_compte_aussi(client):
    """Sinon on pourrait tester des mots de passe sans limite sur des comptes qui n'existent pas encore."""
    for _ in range(5):
        await login(client, "nouveau@test.ca", "faux")
    assert (await login(client, "nouveau@test.ca", "faux")).status_code == 429
