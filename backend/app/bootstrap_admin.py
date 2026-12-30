"""One-time admin bootstrap; password is read from stdin, never from argv."""
import asyncio
import sys

from sqlalchemy import select

from app.main import Session, User, hash_password


async def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python -m app.bootstrap_admin EMAIL < password_stdin")
    email = sys.argv[1].lower().strip()
    password = sys.stdin.readline().rstrip("\r\n")
    if "@" not in email or len(password) < 10:
        raise SystemExit("Invalid email or password")
    async with Session() as session:
        user = await session.scalar(select(User).where(User.email == email))
        if not user:
            user = User(email=email, password_hash=hash_password(password), is_admin=True)
            session.add(user)
            action = "created"
        else:
            user.password_hash = hash_password(password)
            user.is_admin = True
            action = "updated"
        await session.commit()
    print("Admin account", action)


if __name__ == "__main__":
    asyncio.run(main())
