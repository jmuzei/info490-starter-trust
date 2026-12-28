"""Read settings.toml and secrets.

No-code route: you change the app by editing settings.toml in the GitHub web editor.
Keys never go in settings.toml. They go in Streamlit secrets or environment variables.

If settings.toml has a typo, or a setting is missing or has the wrong kind of
value, the app shows a plain-language message naming the line or setting to
fix, instead of crashing with a long error. The list of settings the app needs
lives in settings_schema.py (next to app.py).
"""
import os
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("APP_DATA_DIR", ROOT / "data"))

# The kinds of value a setting can have (used in settings_schema.py).
TEXT = "text"                  # words in quotes:            name = "HomeSend"
NUMBER = "number"              # a number, no quotes:        flat_fee = 2.99
WHOLE_NUMBER = "whole number"  # no quotes, no decimal point: term_months = 6
LIST = "list"                  # square brackets:            purposes = ["Rent", "Other"]

HOW_TO_WRITE = {
    TEXT: 'text in quotes, for example  name = "My app"',
    NUMBER: "a number without quotes, for example  rate = 0.02",
    WHOLE_NUMBER: "a whole number without quotes or a decimal point, for example  months = 6",
    LIST: 'a list in square brackets, for example  items = ["a", "b"]',
}


class SettingsError(Exception):
    """settings.toml could not be read. The message says what to fix, in plain language."""


def _kind_of(value) -> str:
    if isinstance(value, bool):
        return "true/false"
    if isinstance(value, int):
        return "a whole number"
    if isinstance(value, float):
        return "a number"
    if isinstance(value, str):
        return f'the text "{value}"'
    if isinstance(value, list):
        return "a list"
    if isinstance(value, dict):
        return "a section"
    return type(value).__name__


def _matches(value, kind) -> bool:
    if isinstance(value, bool):  # true/false is never a number or text
        return False
    if kind == TEXT:
        return isinstance(value, str)
    if kind == NUMBER:
        return isinstance(value, (int, float))
    if kind == WHOLE_NUMBER:
        return isinstance(value, int)
    if kind == LIST:
        return isinstance(value, list)
    return False


def _line_of(text: str, key: str) -> int | None:
    """Line number where a setting is written, so the message can point to it."""
    for i, line in enumerate(text.splitlines(), start=1):
        if re.match(rf"\s*{re.escape(key)}\s*=", line):
            return i
    return None


def validate(settings: dict, schema: dict, text: str = "", where: str = "") -> None:
    """Check every setting in `schema` is present and has the right kind of value.

    schema maps a setting name to its kind (TEXT, NUMBER, WHOLE_NUMBER, LIST) or to
    another dict for a [section]. A name ending in "?" is optional. The name "*"
    means "every sub-section here must look like this" (for example [corridors.KES]).
    Raises SettingsError with a message a non-coder can act on.
    """
    for name, kind in schema.items():
        optional = name.endswith("?")
        key = name.rstrip("?")
        if key == "*":
            for sub, value in settings.items():
                validate({sub: value}, {sub: kind}, text, where)
            continue
        label = f"[{where}] {key}" if where else f"[{key}]"
        if key not in settings:
            if optional:
                continue
            if isinstance(kind, dict):
                raise SettingsError(f"settings.toml is missing the section {label}. Add it back (copy it from the "
                                    "original file on GitHub), or undo your last change.")
            raise SettingsError(f"settings.toml is missing the setting `{key}` in the [{where}] section. "
                                f"Add a line like  {key} = ...  under [{where}], or undo your last change.")
        value = settings[key]
        if isinstance(kind, dict):
            if not isinstance(value, dict):
                raise SettingsError(f"In settings.toml, {label} should be a section (a [heading] with settings "
                                    f"under it), but it is {_kind_of(value)}.")
            validate(value, kind, text, f"{where}.{key}" if where else key)
        elif not _matches(value, kind):
            line = _line_of(text, key)
            at = f" (line {line})" if line else ""
            raise SettingsError(f"In settings.toml{at}, the setting `{key}` in [{where}] should be "
                                f"{HOW_TO_WRITE[kind]}, but it is {_kind_of(value)}. Fix that line and commit again.")


def load_settings(path: Path | None = None, schema: dict | None = None) -> dict:
    """Read settings.toml. Raises SettingsError (with a plain-language fix) if it cannot.

    Pass a schema (see settings_schema.py) to also check that every setting the app
    needs is there and has the right kind of value.
    """
    path = Path(path or ROOT / "settings.toml")
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise SettingsError(f"Cannot find {path.name}. It must sit next to app.py.") from None
    except UnicodeDecodeError:
        raise SettingsError("settings.toml contains a character that cannot be read. Retype any curly quotes "
                            "or special symbols you pasted in, using plain keyboard characters.") from None
    try:
        settings = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        found = re.search(r"line (\d+)", str(e))
        n = int(found.group(1)) if found else None
        lines = text.splitlines()
        shown = f"\n\n    {lines[n - 1].strip()}" if n and n <= len(lines) else ""
        where = f" on line {n}" if n else ""
        raise SettingsError(
            f"settings.toml has a typo{where}:{shown}\n\n(Python says: {e}.)\n\n"
            "How to fix: look at that line and the one above it. Every setting looks like  name = value. "
            "Text needs straight quotes on both sides (\"like this\"), numbers have no quotes, and each "
            "[section] name and setting name appears only once. If you are stuck, open the file's History "
            "on GitHub and undo your last change.") from None
    if schema:
        validate(settings, schema, text)
    return settings


def load_settings_or_stop(schema: dict | None = None, path: Path | None = None) -> dict:
    """For app.py: load settings, or show a friendly error on the page and stop the app."""
    try:
        return load_settings(path, schema)
    except SettingsError as e:
        import streamlit as st
        st.error("**The app cannot start because of a problem in settings.toml.**\n\n" + str(e))
        st.stop()


def get_secret(name: str) -> str | None:
    """Look for a key in Streamlit secrets first, then in environment variables.

    Returns None when the key is missing, which switches the app to demo mode
    for that service.
    """
    try:
        import streamlit as st
        if name in st.secrets:
            return str(st.secrets[name])
    except Exception:
        pass  # no secrets file, or running outside Streamlit (for example in tests)
    return os.environ.get(name) or None
