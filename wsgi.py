"""Production entry point, e.g.  gunicorn wsgi:app   or   waitress-serve wsgi:app"""
from website import create_app

app = create_app()
