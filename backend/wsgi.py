"""
WSGI entry point for Render deployment.
Catches any startup crash and returns it as readable JSON.
"""
import sys
import os
import traceback

# ── Try to import the real app ──────────────────────────────────
_import_error = None
_import_tb = None

try:
    from main import app
    print("[WSGI] ✓ app imported successfully", flush=True)
except Exception as _e:
    _import_error = str(_e)
    _import_tb = traceback.format_exc()
    print(f"[WSGI] ✗ FATAL import error: {_e}", flush=True)
    print(_import_tb, flush=True)

    # Build a minimal fallback Flask app that shows the error
    from flask import Flask, jsonify
    from flask_cors import CORS

    app = Flask(__name__)
    CORS(app)

    @app.route('/', defaults={'path': ''}, methods=['GET','POST','PUT','DELETE','OPTIONS'])
    @app.route('/<path:path>', methods=['GET','POST','PUT','DELETE','OPTIONS'])
    def show_error(path=''):
        return jsonify({
            "status": "startup_error",
            "message": "Backend failed to start. See error below.",
            "error": _import_error,
            "traceback": _import_tb,
        }), 500

    @app.route('/api/health')
    def health():
        return jsonify({
            "status": "startup_error",
            "error": _import_error,
            "traceback": _import_tb,
        }), 500
