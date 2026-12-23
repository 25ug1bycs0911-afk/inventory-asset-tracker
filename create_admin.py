"""Create an administrator account: python create_admin.py"""
from getpass import getpass

from pydantic import ValidationError

from backend.auth import create_user
from backend.database import init_db
from backend.errors import Conflict
from backend.schemas import UserCreate

init_db()
username = input("Admin username: ")
full_name = input("Full name: ")
password = getpass("Password (8+ characters, hidden while typing): ")
if password != getpass("Repeat password: "):
    raise SystemExit("Passwords do not match. Run the command again.")
try:
    create_user(UserCreate(username=username, full_name=full_name,
                           password=password, role="admin"))
except ValidationError as err:
    raise SystemExit("; ".join(f"{e['loc'][0]}: {e['msg']}" for e in err.errors()))
except Conflict as err:
    raise SystemExit(str(err))
print("Admin account created.")
