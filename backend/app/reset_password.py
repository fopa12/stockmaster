"""
🔑 Procédure de secours : remettre un mot de passe à neuf quand plus personne ne peut se connecter
(par exemple, le seul administrateur a oublié le sien).

Lancer depuis le dossier backend :  python -m app.reset_password

Pourquoi un script et pas un lien « mot de passe oublié » ?
StockMaster est un outil interne : seuls quelques employés y ont un compte. Un administrateur peut déjà
changer le mot de passe d'un employé (écran Utilisateurs). Pour l'administrateur lui-même, ce script
demande un accès direct à la base de données : seul le propriétaire de l'entreprise l'a, ce qui en fait
une porte de secours plus sûre qu'un e-mail.

Le script :
- remplace le mot de passe (stocké chiffré avec bcrypt, comme d'habitude) ;
- réactive le compte s'il avait été désactivé ;
- efface les échecs de connexion récents de ce compte, pour lever un éventuel blocage.
"""
import asyncio
import getpass

from sqlalchemy import delete, func, select

from app.database import SessionLocal
from app.models import LoginAttempt, Role, User
from app.security import hash_password


async def main():
    print("=== Nouveau mot de passe StockMaster (procédure de secours) ===")
    email = input("E-mail du compte : ").strip().lower()

    async with SessionLocal() as session:
        user = await session.scalar(select(User).where(func.lower(User.email) == email))
        if not user:
            admins = (await session.scalars(
                select(User.email).where(User.role == Role.ADMIN).order_by(User.email)
            )).all()
            print("Aucun compte avec cet e-mail.")
            if admins:
                print("Comptes administrateurs existants : " + ", ".join(admins))
            return

        print(f"Compte trouvé : {user.full_name} ({user.role.value}).")
        password = getpass.getpass("Nouveau mot de passe (8 caractères minimum, il ne s'affiche pas) : ")
        if len(password) < 8:
            print("Mot de passe trop court. Rien n'a été modifié.")
            return
        if len(password.encode()) > 72:
            print("Mot de passe trop long (72 octets maximum). Rien n'a été modifié.")
            return
        if getpass.getpass("Retape le mot de passe : ") != password:
            print("Les deux mots de passe ne correspondent pas. Rien n'a été modifié.")
            return

        user.hashed_password = hash_password(password)
        user.is_active = True
        await session.execute(delete(LoginAttempt).where(func.lower(LoginAttempt.email) == email))
        await session.commit()

    print(f"Mot de passe changé pour {email}. Tu peux te connecter.")


if __name__ == "__main__":
    asyncio.run(main())
