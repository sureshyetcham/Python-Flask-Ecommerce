import razorpay
from flask import current_app


def razorpay_configured() -> bool:
    cfg = current_app.config
    return bool(cfg["RAZORPAY_KEY_ID"] and cfg["RAZORPAY_KEY_SECRET"])


def get_client() -> razorpay.Client:
    cfg = current_app.config
    return razorpay.Client(auth=(cfg["RAZORPAY_KEY_ID"], cfg["RAZORPAY_KEY_SECRET"]))
