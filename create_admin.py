import getpass
from app import create_app
from app.extensions import db
from app.models import User

app = create_app()

with app.app_context():
    print("--- Create an administrator account ---")
    username = input("Admin username: ").strip()
    email = input("Admin email: ").strip().lower()
    full_name = input("Full name: ").strip()
    password = getpass.getpass("Password (min 8 chars, letters + numbers): ")

    if len(password) < 8 or not any(c.isdigit() for c in password) or not any(c.isalpha() for c in password):
        raise SystemExit("Password is too weak. Try again.")

    if User.query.filter((User.username == username) | (User.email == email)).first():
        raise SystemExit("A user with that username or email already exists.")

    admin = User(username=username, email=email, full_name=full_name, role="admin")
    admin.set_password(password)
    db.session.add(admin)
    db.session.commit()
    print(f"Admin '{username}' created successfully.")