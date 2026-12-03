from flask import Blueprint, render_template
from flask_login import current_user
from sqlalchemy import func

from ..extensions import db
from ..models import Category, Site
from ..services import recommend_service

main_bp = Blueprint("main", __name__)


def get_stats():
    return {
        "sites": Site.query.count(),
        "categories": Category.query.count(),
        "states": db.session.query(func.count(func.distinct(Site.state))).scalar(),
        "views": db.session.query(func.coalesce(func.sum(Site.view_count), 0)).scalar(),
    }


@main_bp.route("/")
def index():
    featured = Site.query.filter_by(is_featured=True).limit(6).all()
    categories = Category.query.order_by(Category.name).all()
    return render_template(
        "index.html", featured=featured, categories=categories, stats=get_stats()
    )


@main_bp.route("/dashboard")
def dashboard():
    popular = Site.query.order_by(Site.view_count.desc()).limit(4).all()
    recent = Site.query.order_by(Site.created_at.desc()).limit(4).all()
    featured = Site.query.filter_by(is_featured=True).limit(6).all()

    recommended, personalised = [], False
    if current_user.is_authenticated:
        recommended, personalised = recommend_service.recommend_for_user(current_user.user_id)

    return render_template(
        "dashboard.html",
        popular=popular, recent=recent, featured=featured, stats=get_stats(),
        recommended=recommended, personalised=personalised,
    )