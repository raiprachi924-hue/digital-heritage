from flask import Blueprint, render_template, redirect, url_for, flash, request
from sqlalchemy import func

from ..extensions import db
from ..models import Site, SiteImage, UserContribution
from ..services import storage_service
from ..utils.decorators import admin_required

review_bp = Blueprint("review", __name__, url_prefix="/admin/contributions")


@review_bp.before_request
@admin_required
def restrict_to_admins():
    return None


@review_bp.route("/")
def queue():
    status = request.args.get("status", "pending")
    if status not in ("pending", "approved", "rejected", "all"):
        status = "pending"

    query = UserContribution.query
    if status != "all":
        query = query.filter_by(status=status)
    items = query.order_by(UserContribution.contribution_id.desc()).limit(100).all()
    return render_template("admin/contributions.html", items=items, status=status)


@review_bp.route("/<int:contribution_id>")
def view(contribution_id):
    c = db.get_or_404(UserContribution, contribution_id)
    return render_template("admin/contribution_review.html", c=c)


@review_bp.route("/<int:contribution_id>/approve", methods=["POST"])
def approve(contribution_id):
    c = db.get_or_404(UserContribution, contribution_id)
    if c.status != "pending":
        flash("This submission has already been reviewed.", "warning")
        return redirect(url_for("review.queue"))

    note = request.form.get("note", "").strip()[:255]
    try:
        # Publish it as a real heritage entry
        site = Site(
            title=c.title,
            category_id=c.category_id,
            state=c.state,
            description=c.description,
            is_featured=False,
        )
        db.session.add(site)
        db.session.flush()

        if c.image_url:
            db.session.add(SiteImage(
                site_id=site.site_id,
                image_url=c.image_url,
                caption=f"Contributed by {c.user.username}",
                is_primary=True,
            ))

        c.status = "approved"
        c.admin_note = note or None
        c.reviewed_at = func.now()
        db.session.commit()
        flash(f"Approved and published '{c.title}'.", "success")
    except Exception:
        db.session.rollback()
        flash("Could not approve the submission.", "danger")
    return redirect(url_for("review.queue"))


@review_bp.route("/<int:contribution_id>/reject", methods=["POST"])
def reject(contribution_id):
    c = db.get_or_404(UserContribution, contribution_id)
    if c.status != "pending":
        flash("This submission has already been reviewed.", "warning")
        return redirect(url_for("review.queue"))

    note = request.form.get("note", "").strip()[:255]
    if not note:
        flash("Please give a short reason, so the contributor knows why.", "warning")
        return redirect(url_for("review.view", contribution_id=c.contribution_id))

    try:
        storage_service.delete_image(c.image_url)   # rejected photos are not kept
        c.image_url = None
        c.status = "rejected"
        c.admin_note = note
        c.reviewed_at = func.now()
        db.session.commit()
        flash(f"Rejected '{c.title}'.", "info")
    except Exception:
        db.session.rollback()
        flash("Could not reject the submission.", "danger")
    return redirect(url_for("review.queue"))