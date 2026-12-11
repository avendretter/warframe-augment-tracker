"""Entry point for both development and production (gunicorn)."""

from tracker import create_app

app = create_app()

if __name__ == "__main__":
    from tracker.config import HOST, PORT

    app.run(debug=False, host=HOST, port=PORT)
