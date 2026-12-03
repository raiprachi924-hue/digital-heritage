from flask_wtf import FlaskForm
from flask_wtf.file import FileField, FileAllowed
from wtforms import (
    StringField, PasswordField, SubmitField, TextAreaField,
    SelectField, DecimalField, BooleanField,
)
from wtforms.validators import (
    DataRequired, Email, Length, EqualTo, Regexp, ValidationError,
    Optional, NumberRange,
)

from .models import User


class RegisterForm(FlaskForm):
    full_name = StringField("Full name", validators=[DataRequired(), Length(max=100)])
    username = StringField(
        "Username",
        validators=[
            DataRequired(),
            Length(min=3, max=50),
            Regexp(r"^[A-Za-z0-9_]+$",
                   message="Use only letters, numbers and underscores."),
        ],
    )
    email = StringField("Email", validators=[DataRequired(), Email(), Length(max=120)])
    password = PasswordField("Password", validators=[DataRequired(), Length(min=8, max=128)])
    confirm = PasswordField(
        "Confirm password",
        validators=[DataRequired(), EqualTo("password", message="Passwords must match.")],
    )
    submit = SubmitField("Create account")

    def validate_username(self, field):
        if User.query.filter_by(username=field.data.strip()).first():
            raise ValidationError("That username is already taken.")

    def validate_email(self, field):
        if User.query.filter_by(email=field.data.strip().lower()).first():
            raise ValidationError("An account with that email already exists.")

    def validate_password(self, field):
        pw = field.data or ""
        if not (any(c.isalpha() for c in pw) and any(c.isdigit() for c in pw)):
            raise ValidationError("Password must contain at least one letter and one number.")


class LoginForm(FlaskForm):
    identifier = StringField("Username or email", validators=[DataRequired(), Length(max=120)])
    password = PasswordField("Password", validators=[DataRequired(), Length(max=128)])
    submit = SubmitField("Log in")


class ProfileForm(FlaskForm):
    full_name = StringField("Full name", validators=[DataRequired(), Length(max=100)])
    submit = SubmitField("Save changes")


class SiteForm(FlaskForm):
    title = StringField("Title", validators=[DataRequired(), Length(max=150)])
    category_id = SelectField("Category", coerce=int, validators=[DataRequired()])
    state = StringField("State / Region", validators=[Optional(), Length(max=60)])
    city = StringField("City / Place", validators=[Optional(), Length(max=80)])
    period = StringField("Historical period", validators=[Optional(), Length(max=80)])
    description = TextAreaField("Description", validators=[DataRequired(), Length(max=5000)])
    historical_background = TextAreaField("Historical background", validators=[Optional(), Length(max=10000)])
    interesting_facts = TextAreaField("Interesting facts", validators=[Optional(), Length(max=5000)])
    latitude = DecimalField("Latitude", validators=[Optional(), NumberRange(min=-90, max=90)])
    longitude = DecimalField("Longitude", validators=[Optional(), NumberRange(min=-180, max=180)])
    is_featured = BooleanField("Show as featured")
    image = FileField(
        "Add an image (JPG, PNG or WEBP, max 5 MB)",
        validators=[FileAllowed(["jpg", "jpeg", "png", "webp"], "Images only.")],
    )
    caption = StringField("Image caption", validators=[Optional(), Length(max=200)])
    submit = SubmitField("Save")
    


class ContributionForm(FlaskForm):
    title = StringField("Title", validators=[DataRequired(), Length(min=3, max=150)])
    category_id = SelectField("Category", coerce=int, validators=[DataRequired()])
    state = StringField("State / Region", validators=[Optional(), Length(max=60)])
    description = TextAreaField(
        "Description or story",
        validators=[DataRequired(), Length(min=30, max=5000,
                    message="Please write at least 30 characters.")],
    )
    image = FileField(
        "Photograph (optional, JPG, PNG or WEBP, max 5 MB)",
        validators=[FileAllowed(["jpg", "jpeg", "png", "webp"], "Images only.")],
    )
    confirm = BooleanField(
        "I confirm this is my own work or I have permission to share it.",
        validators=[DataRequired(message="Please confirm before submitting.")],
    )
    submit = SubmitField("Submit for review")