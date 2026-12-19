"""
WSGI entry point for Render deployment.
Catches any startup crash and shows exact error as JSON.
"""
import sys
import os
import traceback

_import_error = None
_import_tb = None

try:
    from main import app
    print("[WSGI] app loaded OK", flush=True)
except Exception as _e:
    _import_error = str(_e)
    _import_tb = traceback.format_exc()
    print("[WSGI] CRASH:", _import_error, flush=True)
    print(_import_tb, flush=True)

    from flask import Flask, jsonify
    from flask_cors import CORS
    app = Flask(__name__)
    CORS(app, origins="*")

    @app.route("/", defaults={"path": ""})
    @app.route("/<path:path>")
    def err(path=""):
        return jsonify({
            "status": "startup_error",
            "error": _import_error,
            "traceback": _import_tb
        }), 500
