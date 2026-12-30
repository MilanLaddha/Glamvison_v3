"""Create the first administrator:  ADMIN_PASSWORD='...' python -m app.cli create-admin you@example.com"""
import getpass, os, sys
from sqlalchemy import select
from .db import Base, engine, SessionLocal
from .models import User
from .security import hash_password

if __name__ == "__main__":
    if len(sys.argv) == 2 and sys.argv[1] == "gen-keys":
        import secrets
        from cryptography.fernet import Fernet
        print("SECRET_KEY=" + secrets.token_urlsafe(48))
        print("ENCRYPTION_KEYS=" + Fernet.generate_key().decode())
        sys.exit(0)
    if len(sys.argv) != 3 or sys.argv[1] != "create-admin":
        sys.exit("usage: python -m app.cli create-admin EMAIL | gen-keys")
    pw = os.environ.get("ADMIN_PASSWORD") or getpass.getpass("Admin password (min 12 chars): ")
    if len(pw) < 12:
        sys.exit("Password too short")
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        email = sys.argv[2].lower()
        u = db.scalar(select(User).where(User.email == email))
        if u:
            u.role, u.password_hash = "ADMIN", hash_password(pw)
        else:
            db.add(User(email=email, password_hash=hash_password(pw), role="ADMIN", display_name="Admin"))
        db.commit()
    print("Admin ready:", email)
