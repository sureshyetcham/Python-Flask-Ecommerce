"""Development entry point:  python main.py   (production uses wsgi.py)."""
import os

from website import create_app

app = create_app()

if __name__ == "__main__":
    app.run(host=os.getenv("FLASK_HOST", "127.0.0.1"), port=int(os.getenv("PORT", "5000")),
            debug=app.config["DEBUG"])
