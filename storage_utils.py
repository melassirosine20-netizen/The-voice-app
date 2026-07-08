"""
storage_utils.py
Local persistence for the app: settings (API key, last voice used) and
a history log of previously generated files. Everything is stored as
JSON inside the app's private data directory (App.user_data_dir), which
requires no runtime permissions on any Android version and is the
correct place for app-owned files.
"""

import os
import json
import datetime

SETTINGS_FILENAME = "settings.json"
HISTORY_FILENAME = "history.json"
OUTPUT_SUBDIR = "voiceovers"


def get_output_dir(user_data_dir):
    path = os.path.join(user_data_dir, OUTPUT_SUBDIR)
    os.makedirs(path, exist_ok=True)
    return path


def _settings_path(user_data_dir):
    return os.path.join(user_data_dir, SETTINGS_FILENAME)


def _history_path(user_data_dir):
    return os.path.join(user_data_dir, HISTORY_FILENAME)


def load_settings(user_data_dir):
    path = _settings_path(user_data_dir)
    if not os.path.isfile(path):
        return {"api_key": "", "last_voice": ""}
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return {"api_key": "", "last_voice": ""}


def save_settings(user_data_dir, settings):
    path = _settings_path(user_data_dir)
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(settings, f)
    except OSError:
        pass


def load_history(user_data_dir):
    path = _history_path(user_data_dir)
    if not os.path.isfile(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return []


def add_history_entry(user_data_dir, filepath, voice_label, char_count):
    history = load_history(user_data_dir)
    entry = {
        "filepath": filepath,
        "filename": os.path.basename(filepath),
        "voice": voice_label,
        "characters": char_count,
        "created_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
    }
    history.insert(0, entry)
    history = history[:50]  # keep the last 50 entries
    path = _history_path(user_data_dir)
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(history, f)
    except OSError:
        pass
    return history


def clear_missing_history(user_data_dir):
    """Drop history entries whose underlying file no longer exists."""
    history = load_history(user_data_dir)
    filtered = [h for h in history if os.path.isfile(h.get("filepath", ""))]
    if len(filtered) != len(history):
        path = _history_path(user_data_dir)
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(filtered, f)
        except OSError:
            pass
    return filtered
