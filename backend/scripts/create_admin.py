import argparse
from getpass import getpass

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.schemas import Register
from app.core.security import passwords
from app.db.models import User
from app.db.session import engine


def main():
    parser = argparse.ArgumentParser(description="Provision a local administrator.")
    parser.add_argument("email")
    parser.add_argument("--name", default="Store administrator")
    args = parser.parse_args()
    password = getpass("Admin password (at least 12 characters): ")
    if password != getpass("Confirm admin password: "):
        parser.exit(2, "Passwords do not match.\n")
    try:
        data = Register(email=args.email, name=args.name, password=password)
    except ValidationError as error:
        for problem in error.errors(include_input=False):
            parser.error(f"{problem['loc'][0]}: {problem['msg']}")
    with Session(engine()) as db:
        if db.scalar(select(User.id).where(User.email == data.email.lower())):
            parser.exit(2, "An account already uses that email.\n")
        db.add(User(email=data.email.lower(), name=data.name, role="admin", password_hash=passwords.hash(password)))
        db.commit()
    print("Admin created.")


if __name__ == "__main__":
    main()

