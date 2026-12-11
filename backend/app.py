from flask import Flask, send_from_directory, jsonify, request
from pathlib import Path
from backend.config import SECRET_KEY, BASE_DIR
from backend.models.db import init_db
from backend.routes.api import api

app = Flask(__name__, static_folder=str(BASE_DIR / 'frontend' / 'src'), static_url_path='/assets')
app.secret_key = SECRET_KEY
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax', SESSION_COOKIE_SECURE=False, MAX_CONTENT_LENGTH=8*1024*1024)
app.register_blueprint(api)

@app.get('/')
def index(): return send_from_directory(BASE_DIR / 'frontend', 'index.html')

@app.get('/<path:path>')
def frontend_fallback(path):
    candidate = BASE_DIR / 'frontend' / path
    if candidate.is_file(): return send_from_directory(BASE_DIR / 'frontend', path)
    return send_from_directory(BASE_DIR / 'frontend', 'index.html')

@app.errorhandler(404)
def not_found(_):
    if request.path.startswith('/api/'): return jsonify({"success":False,"message":"API endpoint not found"}),404
    return send_from_directory(BASE_DIR / 'frontend','index.html')

if __name__ == '__main__':
    init_db()
    app.run(host='127.0.0.1', port=5000, debug=True)
