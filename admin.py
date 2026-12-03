from flask import Blueprint, render_template, redirect, url_for, flash, request
from flask_login import current_user
from sqlalchemy import func, or_

from ..extensions import db
from ..forms import SiteForm
from ..models import Category, Site, SiteImage, User, Favorite
from ..services import storage_service
from ..utils.decorators import admin_required

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


@admin_bp.before_request
@admin_required
def restrict_to_admins():
    """Runs before every /admin page: non-admins are blocked."""
    return None


def category_choices():
    return [(c.category_id, c.name) for c in Category.query.order_by(Category.name)]


def apply_form(site, form):
    site.title = form.title.data.strip()
    site.category_id = form.category_id.data
    site.state = (form.state.data or "").strip() or None
    site.city = (form.city.data or "").strip() or None
    site.period = (form.period.data or "").strip() or None
    site.description = form.description.data.strip()
    site.historical_background = (form.historical_background.data or "").strip() or None
    site.interesting_facts = (form.interesting_facts.data or "").strip() or None
    site.latitude = form.latitude.data
    site.longitude = form.longitude.data
    site.is_featured = bool(form.is_featured.data)


def save_uploaded_image(site, form):
    """Saves the uploaded image (if any) and links it to the site."""
    upload = form.image.data
    if upload and getattr(upload, "filename", ""):
        url = storage_service.save_image(upload)
        has_images = SiteImage.query.filter_by(site_id=site.site_id).count() > 0
        db.session.add(SiteImage(
            site_id=site.site_id,
            image_url=url,
            caption=(form.caption.data or "").strip() or None,
            is_primary=not has_images,
        ))


# ---------- Overview ----------
@admin_bp.route("/")
def dashboard():
    stats = {
        "sites": Site.query.count(),
        "users": User.query.count(),
        "admins": User.query.filter_by(role="admin").count(),
        "favorites": Favorite.query.count(),
        "views": db.session.query(func.coalesce(func.sum(Site.view_count), 0)).scalar(),
    }
    recent_sites = Site.query.order_by(Site.site_id.desc()).limit(5).all()
    recent_users = User.query.order_by(User.user_id.desc()).limit(5).all()
    return render_template(
        "admin/dashboard.html",
        stats=stats, recent_sites=recent_sites, recent_users=recent_users,
    )


# ---------- Heritage entries ----------
@admin_bp.route("/sites")
def sites():
    q = request.args.get("q", "").strip()[:100]
    page = request.args.get("page", 1, type=int)

    query = Site.query
    if q:
        like = f"%{q}%"
        query = query.filter(or_(Site.title.ilike(like), Site.state.ilike(like)))

    results = query.order_by(Site.site_id.desc()).paginate(
        page=page, per_page=10, error_out=False
    )
    return render_template("admin/sites.html", results=results, q=q)


@admin_bp.route("/sites/new", methods=["GET", "POST"])
def new_site():
    form = SiteForm()
    form.category_id.choices = category_choices()

    if form.validate_on_submit():
        site = Site()
        apply_form(site, form)
        try:
            db.session.add(site)
            db.session.flush()            # gives the new site its ID
            save_uploaded_image(site, form)
            db.session.commit()
        except ValueError as e:           # bad image
            db.session.rollback()
            flash(str(e), "danger")
            return render_template("admin/site_form.html", form=form, site=None)
        except Exception:
            db.session.rollback()
            flash("Could not save the entry. Please try again.", "danger")
            return render_template("admin/site_form.html", form=form, site=None)

        flash("Heritage entry added.", "success")
        return redirect(url_for("admin.sites"))

    return render_template("admin/site_form.html", form=form, site=None)


@admin_bp.route("/sites/<int:site_id>/edit", methods=["GET", "POST"])
def edit_site(site_id):
    site = db.get_or_404(Site, site_id)
    form = SiteForm(obj=site)
    form.category_id.choices = category_choices()

    if form.validate_on_submit():
        apply_form(site, form)
        try:
            save_uploaded_image(site, form)
            db.session.commit()
        except ValueError as e:
            db.session.rollback()
            flash(str(e), "danger")
            return render_template("admin/site_form.html", form=form, site=site)
        except Exception:
            db.session.rollback()
            flash("Could not update the entry. Please try again.", "danger")
            return render_template("admin/site_form.html", form=form, site=site)

        flash("Heritage entry updated.", "success")
        return redirect(url_for("admin.edit_site", site_id=site.site_id))

    return render_template("admin/site_form.html", form=form, site=site)


@admin_bp.route("/sites/<int:site_id>/delete", methods=["POST"])
def delete_site(site_id):
    site = db.get_or_404(Site, site_id)
    title = site.title
    try:
        for img in SiteImage.query.filter_by(site_id=site_id).all():
            storage_service.delete_image(img.image_url)
        SiteImage.query.filter_by(site_id=site_id).delete()
        Favorite.query.filter_by(site_id=site_id).delete()
        db.session.delete(site)
        db.session.commit()
        flash(f"Deleted '{title}'.", "info")
    except Exception:
        db.session.rollback()
        flash("Could not delete the entry.", "danger")
    return redirect(url_for("admin.sites"))


@admin_bp.route("/images/<int:image_id>/delete", methods=["POST"])
def delete_image(image_id):
    img = db.get_or_404(SiteImage, image_id)
    site_id = img.site_id
    try:
        storage_service.delete_image(img.image_url)
        db.session.delete(img)
        db.session.commit()
        flash("Image removed.", "info")
    except Exception:
        db.session.rollback()
        flash("Could not remove the image.", "danger")
    return redirect(url_for("admin.edit_site", site_id=site_id))


# ---------- Users ----------
@admin_bp.route("/users")
def users():
    all_users = User.query.order_by(User.user_id).all()
    return render_template("admin/users.html", users=all_users)


def _get_other_user(user_id):
    user = db.get_or_404(User, user_id)
    if user.user_id == current_user.user_id:
        flash("You cannot change your own account here.", "warning")
        return None
    return user


@admin_bp.route("/users/<int:user_id>/toggle-active", methods=["POST"])
def toggle_active(user_id):
    user = _get_other_user(user_id)
    if user:
        user.is_active = not user.is_active
        db.session.commit()
        state = "activated" if user.is_active else "deactivated"
        flash(f"User '{user.username}' {state}.", "success")
    return redirect(url_for("admin.users"))


@admin_bp.route("/users/<int:user_id>/toggle-role", methods=["POST"])
def toggle_role(user_id):
    user = _get_other_user(user_id)
    if user:
        user.role = "user" if user.role == "admin" else "admin"
        db.session.commit()
        flash(f"User '{user.username}' is now {user.role}.", "success")
    return redirect(url_for("admin.users"))