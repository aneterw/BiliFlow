import os
import sys

if getattr(sys, "frozen", False):
    APP_DIR = os.path.dirname(sys.executable)
    RESOURCE_DIR = getattr(sys, "_MEIPASS", APP_DIR)
else:
    APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    RESOURCE_DIR = APP_DIR


def app_path(*parts: str) -> str:
    return os.path.join(APP_DIR, *parts)


def resource_path(*parts: str) -> str:
    return os.path.join(RESOURCE_DIR, *parts)
