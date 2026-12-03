from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash

from .extensions import db, login_manager


class User(UserMixin, db.Model):
    __tablename__ = "users"

    user_id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    full_name = db.Column(db.String(100))
    role = db.Column(db.String(10), nullable=False, default="user")
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime)

    def get_id(self):
        return str(self.user_id)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    @property
    def is_admin(self):
        return self.role == "admin"


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


class Category(db.Model):
    __tablename__ = "heritagecategories"

    category_id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), nullable=False, unique=True)
    description = db.Column(db.String(255))
    icon = db.Column(db.String(50))

    sites = db.relationship("Site", backref="category", lazy=True)


class Site(db.Model):
    __tablename__ = "heritagesites"

    site_id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(150), nullable=False)
    category_id = db.Column(
        db.Integer, db.ForeignKey("heritagecategories.category_id"), nullable=False
    )
    state = db.Column(db.String(60))
    city = db.Column(db.String(80))
    period = db.Column(db.String(80))
    description = db.Column(db.Text)
    historical_background = db.Column(db.Text)
    interesting_facts = db.Column(db.Text)
    latitude = db.Column(db.Numeric(9, 6))
    longitude = db.Column(db.Numeric(9, 6))
    is_featured = db.Column(db.Boolean, default=False)
    view_count = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime)

    images = db.relationship("SiteImage", backref="site", lazy=True)


class SiteImage(db.Model):
    __tablename__ = "heritageimages"

    image_id = db.Column(db.Integer, primary_key=True)
    site_id = db.Column(
        db.Integer, db.ForeignKey("heritagesites.site_id"), nullable=False
    )
    image_url = db.Column(db.String(500), nullable=False)
    caption = db.Column(db.String(200))
    is_primary = db.Column(db.Boolean, default=False)
    


class Favorite(db.Model):
    __tablename__ = "favorites"

    favorite_id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.user_id"), nullable=False)
    site_id = db.Column(db.Integer, db.ForeignKey("heritagesites.site_id"), nullable=False)
    saved_at = db.Column(db.DateTime)
    


class UserContribution(db.Model):
    __tablename__ = "usercontributions"

    contribution_id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.user_id"), nullable=False)
    title = db.Column(db.String(150), nullable=False)
    category_id = db.Column(db.Integer, db.ForeignKey("heritagecategories.category_id"))
    state = db.Column(db.String(60))
    description = db.Column(db.Text, nullable=False)
    image_url = db.Column(db.String(500))
    status = db.Column(db.String(10), nullable=False, default="pending")
    admin_note = db.Column(db.String(255))
    submitted_at = db.Column(db.DateTime)
    reviewed_at = db.Column(db.DateTime)

    user = db.relationship("User", backref="contributions")
    category = db.relationship("Category")
    


class ChatHistory(db.Model):
    __tablename__ = "chathistory"

    chat_id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.user_id"), nullable=True)
    user_message = db.Column(db.Text, nullable=False)
    bot_response = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime)