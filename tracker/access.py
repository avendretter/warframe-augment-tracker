"""Single-user tracker access control; sessions live only in this process."""
import hmac
import os
import secrets
import threading
import time

from flask import abort, current_app, g, make_response, redirect, render_template, request

_COOKIE = "tracker_session"
_TTL = 12 * 60 * 60
_sessions = {}
_lock = threading.Lock()


def configure_access(app):
    secret = os.environ.get("TRACKER_ACCESS_SECRET", "")
    if secret and not 32 <= len(secret.encode()) <= 1024:
        raise RuntimeError("TRACKER_ACCESS_SECRET must be empty or 32–1024 bytes")
    secure = os.environ.get("TRACKER_COOKIE_SECURE", "true").lower()
    if secure not in ("true", "false"):
        raise RuntimeError("TRACKER_COOKIE_SECURE must be true or false")
    app.config.update(ACCESS_SECRET=secret, ACCESS_COOKIE_SECURE=secure == "true")


def _session():
    token = request.cookies.get(_COOKIE, "")
    with _lock:
        entry = _sessions.get(token)
        if entry and entry["expires"] > time.time():
            return entry
        _sessions.pop(token, None)
    return None


def _new_session(authenticated=False):
    token = secrets.token_urlsafe(32)
    entry = {"authenticated": authenticated, "csrf": secrets.token_urlsafe(32), "expires": time.time() + _TTL}
    with _lock:
        now = time.time()
        for old in [key for key, value in _sessions.items() if value["expires"] <= now]:
            del _sessions[old]
        _sessions[token] = entry
    return token, entry


def _cookie(response, token):
    response.set_cookie(_COOKIE, token, max_age=_TTL, httponly=True,
                        secure=current_app.config["ACCESS_COOKIE_SECURE"], samesite="Strict", path="/")
    response.headers["Cache-Control"] = "no-store"
    return response


def install_access(app):
    @app.before_request
    def access_gate():
        if request.endpoint == "static":
            return
        session = _session()
        if not current_app.config["ACCESS_SECRET"]:
            if request.endpoint == "tracker_login":
                return redirect("/")
            if request.method in ("GET", "HEAD", "OPTIONS"):
                if not session:
                    g.new_tracker_token, session = _new_session(True)
                g.tracker_session = session
                return
            if not session or not hmac.compare_digest(
                session["csrf"].encode(), request.headers.get("X-CSRF-Token", "").encode()
            ):
                abort(403)
            return
        if request.endpoint == "tracker_login":
            if request.method == "POST":
                supplied = request.form.get("csrf", "")
                if not session or not hmac.compare_digest(session["csrf"].encode(), supplied.encode()):
                    abort(403)
                candidate = request.form.get("secret", "")
                if len(candidate.encode()) <= 1024 and hmac.compare_digest(
                    candidate.encode(), current_app.config["ACCESS_SECRET"].encode()
                ):
                    with _lock:
                        _sessions.pop(request.cookies.get(_COOKIE, ""), None)
                    token, _ = _new_session(True)
                    return _cookie(redirect("/"), token)
                return render_template("tracker_login.html", csrf=session["csrf"], error=True), 401
            token, session = _new_session()
            return _cookie(make_response(render_template("tracker_login.html", csrf=session["csrf"])), token)
        if not session or not session["authenticated"]:
            if request.path.startswith("/api/"):
                return {"error": "Authentication required"}, 401
            return redirect("/login")
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            supplied = request.headers.get("X-CSRF-Token", "")
            if not hmac.compare_digest(session["csrf"].encode(), supplied.encode()):
                abort(403)

    @app.context_processor
    def csrf_context():
        session = getattr(g, "tracker_session", None) or _session()
        return {"tracker_csrf": session["csrf"] if session else ""}

    @app.route("/login", methods=["GET", "POST"])
    def tracker_login():
        raise AssertionError("handled by access gate")

    @app.after_request
    def no_cache(response):
        if getattr(g, "new_tracker_token", None):
            _cookie(response, g.new_tracker_token)
        response.headers["Cache-Control"] = "no-store"
        return response
