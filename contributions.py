from flask import Blueprint, render_template, redirect, url_for, flash
from flask_login import login_required, current_user

from ..extensions import db
from ..forms import ContributionForm
from ..models import Category, UserContribution
from ..services import storage_service

contrib_bp = Blueprint("contrib", __name__)

MAX_PENDING_PER_USER = 10


def category_choices():
    return [(c.category_id, c.name) for c in Category.query.order_by(Category.name)]


@contrib_bp.route("/contribute", methods=["GET", "POST"])
@login_required
def contribute():
    form = ContributionForm()
    form.category_id.choices = category_choices()

    if form.validate_on_submit():
        pending = UserContribution.query.filter_by(
            user_id=current_user.user_id, status="pending"
        ).count()
        if pending >= MAX_PENDING_PER_USER:
            flash("You already have several submissions waiting for review. "
                  "Please wait until they are reviewed.", "warning")
            return render_template("contributions/form.html", form=form)

        image_url = None
        try:
            upload = form.image.data
            if upload and getattr(upload, "filename", ""):
                image_url = storage_service.save_image(upload)

            contribution = UserContribution(
                user_id=current_user.user_id,
                title=form.title.data.strip(),
                category_id=form.category_id.data,
                state=(form.state.data or "").strip() or None,
                description=form.description.data.strip(),
                image_url=image_url,
                status="pending",
            )
            db.session.add(contribution)
            db.session.commit()
        except ValueError as e:               # invalid image
            db.session.rollback()
            flash(str(e), "danger")
            return render_template("contributions/form.html", form=form)
        except Exception:
            db.session.rollback()
            if image_url:
                storage_service.delete_image(image_url)
            flash("Could not save your submission. Please try again.", "danger")
            return render_template("contributions/form.html", form=form)

        flash("Thank you! Your submission is waiting for administrator approval.", "success")
        return redirect(url_for("contrib.my_contributions"))

    return render_template("contributions/form.html", form=form)


@contrib_bp.route("/my-contributions")
@login_required
def my_contributions():
    items = (
        UserContribution.query.filter_by(user_id=current_user.user_id)
        .order_by(UserContribution.contribution_id.desc())
        .all()
    )
    return render_template("contributions/mine.html", items=items)


@contrib_bp.route("/my-contributions/<int:contribution_id>/delete", methods=["POST"])
@login_required
def delete_contribution(contribution_id):
    c = db.get_or_404(UserContribution, contribution_id)

    # Users can only withdraw their own submissions, and only while pending
    if c.user_id != current_user.user_id or c.status != "pending":
        flash("You cannot delete that submission.", "danger")
        return redirect(url_for("contrib.my_contributions"))

    try:
        storage_service.delete_image(c.image_url)
        db.session.delete(c)
        db.session.commit()
        flash("Submission withdrawn.", "info")
    except Exception:
        db.session.rollback()
        flash("Could not withdraw the submission.", "danger")
    return redirect(url_for("contrib.my_contributions"))