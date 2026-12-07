"""Gold report configuration loader.

Reads secrets from environment variables, falling back to a local,
untracked gold_config_local.py sitting next to this file (live machine
only). Never commit real keys here.
"""
import os

try:
    import gold_config_local as _local
except ImportError:
    _local = None

def _get(name, default=""):
    if os.environ.get(name):
        return os.environ[name]
    if _local is not None and hasattr(_local, name):
        return getattr(_local, name)
    return default

NVIDIA_API_KEY = _get("NVIDIA_API_KEY")
NVIDIA_MODEL = _get("NVIDIA_MODEL", "nvidia/nemotron-3.5-super-vl-120b-a12b")
TELEGRAM_BOT_TOKEN = _get("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = _get("TELEGRAM_CHAT_ID")
ONEDRIVE_PATH = _get("ONEDRIVE_PATH", "/home/ubuntu/onedrive_data/Gold_Reports")
USER_AGENT = _get("USER_AGENT", "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36")
