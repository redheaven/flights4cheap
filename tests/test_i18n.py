"""Every UI and server string must have Ukrainian and English versions."""
import json
import re
from pathlib import Path

from app.i18n import MESSAGES

APP = Path(__file__).resolve().parent.parent / "app"


def _js_keys() -> set[str]:
    src = (APP / "static" / "app.js").read_text()
    keys = {k.replace("\\\\", "\\") for k in re.findall(r'\bt\("((?:[^"\\]|\\.)*)"', src)}
    # Keys passed through t() indirectly: country presets, watch templates, static HTML.
    keys |= set(re.findall(r'^\s+"([^"]+)": \[', src[src.index("COUNTRY_PRESETS = {"):src.index("// ---------- chip input")], re.M))
    keys |= set(re.findall(r'name: "([^"]+)"', src[src.index("const TEMPLATES"):src.index("async function pageWatches")]))
    keys |= set(re.findall(r'data-t(?:-title)?="([^"]+)"', (APP / "static" / "index.html").read_text()))
    return keys


def _py_keys() -> set[str]:
    keys = set()
    for f in APP.rglob("*.py"):
        keys |= set(re.findall(r'\btr\("((?:[^"\\]|\\.)*)"', f.read_text()))
    for f in (APP / "templates").glob("*.html"):
        keys |= set(re.findall(r'\bt\("([^"]+)"', f.read_text()))
    return keys


def test_ui_strings_translated():
    d = json.loads((APP / "static" / "i18n.json").read_text())
    keys = _js_keys()
    assert len(keys) > 200
    for lang in ("uk", "en"):
        missing = sorted(k for k in keys if k not in d[lang])
        assert not missing, f"{lang}: {missing}"


def test_server_strings_translated():
    keys = _py_keys()
    assert len(keys) > 50
    for lang in ("uk", "en"):
        missing = sorted(k for k in keys if k not in MESSAGES[lang])
        assert not missing, f"{lang}: {missing}"
