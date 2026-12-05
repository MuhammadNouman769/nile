"""cPanel "Setup Python App": set the startup file to passenger_wsgi.py and the entry point to application."""
from core.wsgi import application  # noqa: F401
