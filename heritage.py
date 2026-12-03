from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from ..services import recommend_service

from ..extensions import db
from ..models import Category, Site, Favorite
from .auth import is_safe_url

heritage_bp = Blueprint("heritage", __name__)

PER_PAGE = 9


@heritage_bp.route("/explore")
def explore():
    q = request.args.get("q", "").strip()[:100]
    state = request.args.get("state", "").strip()[:60]
    period = request.args.get("period", "").strip()[:50]
    category_id = request.args.get("category", type=int)
    page = request.args.get("page", 1, type=int)

    query = Site.query

    if q:
        like = f"%{q}%"
        query = query.filter(
            or_(
                Site.title.ilike(like),
                Site.description.ilike(like),
                Site.historical_background.ilike(like),
                Site.city.ilike(like),
            )
        )
    if state:
        query = query.filter(Site.state == state)
    if category_id:
        query = query.filter(Site.category_id == category_id)
    if period:
        query = query.filter(Site.period.ilike(f"%{period}%"))

    results = query.order_by(Site.title).paginate(
        page=page, per_page=PER_PAGE, error_out=False
    )

    categories = Category.query.order_by(Category.name).all()
    states = [
        row[0]
        for row in db.session.query(Site.state)
        .filter(Site.state.isnot(None))
        .distinct()
        .order_by(Site.state)
        .all()
    ]

    filter_args = {k: v for k, v in request.args.items() if k != "page" and v}

    return render_template(
        "heritage/explore.html",
        results=results,
        categories=categories,
        states=states,
        q=q,
        state=state,
        period=period,
        category_id=category_id,
        filter_args=filter_args,
    )



@heritage_bp.route("/heritage/<int:site_id>")
def detail(site_id):
    site = db.get_or_404(Site, site_id)

    site.view_count = (site.view_count or 0) + 1
    db.session.commit()

    related = recommend_service.similar_sites(site, limit=3)
    return render_template("heritage/detail.html", site=site, related=related)


@heritage_bp.route("/favorites/toggle/<int:site_id>", methods=["POST"])
@login_required
def toggle_favorite(site_id):
    site = db.get_or_404(Site, site_id)

    fav = Favorite.query.filter_by(
        user_id=current_user.user_id, site_id=site.site_id
    ).first()

    try:
        if fav:
            db.session.delete(fav)
            db.session.commit()
            flash(f"Removed '{site.title}' from your favorites.", "info")
        else:
            db.session.add(Favorite(user_id=current_user.user_id, site_id=site.site_id))
            db.session.commit()
            flash(f"Saved '{site.title}' to your favorites.", "success")
    except IntegrityError:
        db.session.rollback()
        flash("That entry is already in your favorites.", "info")
    except Exception:
        db.session.rollback()
        flash("Could not update your favorites. Please try again.", "danger")

    back = request.referrer
    if back and is_safe_url(back):
        return redirect(back)
    return redirect(url_for("heritage.detail", site_id=site.site_id))


@heritage_bp.route("/favorites")
@login_required
def favorites():
    sites = (
        Site.query.join(Favorite, Favorite.site_id == Site.site_id)
        .filter(Favorite.user_id == current_user.user_id)
        .order_by(Favorite.saved_at.desc())
        .all()
    )
    return render_template("heritage/favorites.html", sites=sites)