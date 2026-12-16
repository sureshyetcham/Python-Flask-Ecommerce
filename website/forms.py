from flask_wtf import FlaskForm
from flask_wtf.file import FileAllowed, FileField
from wtforms import (BooleanField, DecimalField, EmailField, IntegerField, PasswordField,
                     StringField, SubmitField)
from wtforms.validators import (DataRequired, Email, EqualTo, InputRequired, Length,
                                NumberRange, Optional)

IMAGE_TYPES = ["jpg", "jpeg", "png", "webp", "gif"]


class LoginForm(FlaskForm):
    email = EmailField("Email address", validators=[DataRequired(), Email()])
    password = PasswordField("Password", validators=[DataRequired()])
    remember = BooleanField("Keep me signed in")
    submit = SubmitField("Sign in")


class SignupForm(FlaskForm):
    username = StringField("Full name", validators=[DataRequired(), Length(min=2, max=80)])
    email = EmailField("Email address", validators=[DataRequired(), Email(), Length(max=120)])
    password = PasswordField("Password", validators=[DataRequired(), Length(min=8, max=128)])
    confirm_password = PasswordField(
        "Confirm password", validators=[DataRequired(), EqualTo("password", message="Passwords do not match.")]
    )
    submit = SubmitField("Create account")


class PasswordChangeForm(FlaskForm):
    current_password = PasswordField("Current password", validators=[DataRequired()])
    new_password = PasswordField("New password", validators=[DataRequired(), Length(min=8, max=128)])
    confirm_new_password = PasswordField(
        "Confirm new password", validators=[DataRequired(), EqualTo("new_password", message="Passwords do not match.")]
    )
    submit = SubmitField("Update password")


class ProductForm(FlaskForm):
    product_name = StringField("Product name", validators=[DataRequired(), Length(max=150)])
    current_price = DecimalField("Selling price (₹)", places=2, validators=[InputRequired(), NumberRange(min=0)])
    previous_price = DecimalField(
        "Original price (₹)", places=2, validators=[Optional(), NumberRange(min=0)],
        description="Shown struck through. Leave empty for no discount.",
    )
    in_stock = IntegerField("Units in stock", validators=[InputRequired(), NumberRange(min=0)])
    picture = FileField("Product image", validators=[FileAllowed(IMAGE_TYPES, "Images only (jpg, png, webp, gif).")])
    flash_sale = BooleanField("Feature in flash sale")
    submit = SubmitField("Save product")
