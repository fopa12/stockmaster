"""
Créer le premier compte administrateur.
Lancer :  python -m app.create_admin
"""
import asyncio
import getpass

from sqlalchemy import func, select

from app.database import SessionLocal
from app.models import Role, User
from app.security import hash_password


async def main():
    print("=== Création du compte administrateur StockMaster ===")
    email = input("E-mail : ").strip().lower()
    full_name = input("Nom complet : ").strip()
    password = getpass.getpass("Mot de passe (8 caractères minimum, il ne s'affiche pas) : ")
    if len(password) < 8:
        print("Mot de passe trop court.")
        return
    if getpass.getpass("Retape le mot de passe : ") != password:
        print("Les deux mots de passe ne correspondent pas.")
        return

    async with SessionLocal() as session:
        if await session.scalar(select(User).where(func.lower(User.email) == email)):
            print("Un compte existe déjà avec cet e-mail.")
            return
        session.add(User(email=email, full_name=full_name, role=Role.ADMIN,
                         hashed_password=hash_password(password)))
        await session.commit()
    print(f"Compte admin créé pour {email}")


if __name__ == "__main__":
    asyncio.run(main())
