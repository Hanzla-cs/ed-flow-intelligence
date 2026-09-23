"""Production configuration and public-response boundaries."""
import os
import subprocess
import sys

from app import app, server


def test_public_layout_has_no_local_path_or_debug_details():
    response = server.test_client().get('/_dash-layout')
    assert response.status_code == 200
    layout = response.get_data(as_text=True)
    assert 'C:\\Users\\' not in layout
    assert '/opt/render/' not in layout
    assert 'Traceback' not in layout
    assert server.debug is False
    assert app.config['suppress_callback_exceptions'] is False


def test_https_hosting_uses_secure_session_cookies():
    env = dict(os.environ, ED_FLOW_HTTPS_ONLY='1')
    check = subprocess.run([sys.executable, '-c',
        'from app import server; assert server.config["SESSION_COOKIE_SECURE"] is True; '
        'assert server.config["SESSION_COOKIE_HTTPONLY"] is True; '
        'assert server.config["SESSION_COOKIE_SAMESITE"] == "Strict"; '
        'assert server.debug is False'], env=env, capture_output=True, text=True)
    assert check.returncode == 0, check.stderr
