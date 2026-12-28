"""Isolated local app. No production configuration is imported in this mode."""

from flask import Blueprint, jsonify
from . import accounts, catalog
from .store import Problem, ready


def register_local(app):
    app.config["MAX_CONTENT_LENGTH"] = 1600000
    bp = Blueprint("local", __name__, url_prefix="/api")
    accounts.register_accounts(bp)
    from .directions import register_directions
    from .trial import Trial
    from .suggestions import register_chat

    cat = catalog.register_catalog(bp)
    trial = Trial()
    register_directions(bp, cat, trial)
    register_chat(bp, cat, trial)
    app.register_blueprint(bp)

    @app.errorhandler(Problem)
    def problem(error):
        return jsonify(error=error.message), error.status

    return ready
