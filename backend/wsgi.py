"""
WSGI entry point for Render deployment.
Wraps main.py import in a try/except so errors are visible in logs.
"""
import sys
import os
import traceback

try:
    from main import app
    print("[WSGI] app imported successfully", flush=True)
except Exception as e:
    print(f"[WSGI] FATAL: Failed to import app: {e}", flush=True)
    traceback.print_exc()
    # Create a minimal fallback app that shows the error
    from flask import Flask, jsonify
    app = Flask(__name__)

    _error = traceback.format_exc()

    @app.route('/', defaults={'path': ''})
    @app.route('/<path:path>')
    def error_page(path):
        return jsonify({
            "status": "startup_error",
            "error": str(e),
            "traceback": _error
        }), 500
