"""Local CAD preferences. Only the setup helper can change a profile."""

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

from .errors import InputError

# The first choice is the recommended setting.
OPTIONS = {
    "units": ("mm", "in"),
    "sketches": ("fully_defined", "allow_underdefined"),
    "constraints": ("dimensions_first", "fixed_when_useful"),
    "holes": ("native_hole", "ask", "custom_feature"),
    "part_names": ("descriptive", "ask", "automatic"),
    "studio_names": ("descriptive", "ask", "automatic"),
    "existing_names": ("preserve", "ask"),
    "feature_names": ("descriptive", "automatic"),
    "variables": ("key_dimensions", "all_driving", "only_on_request"),
    "modeling": ("native_parametric", "prefer_custom_features", "ask"),
    "fasteners": ("iso_metric", "ansi_inch", "ask"),
    "manufacturing": ("ask_when_relevant", "fdm", "resin", "cnc", "sheet_metal", "general"),
    "verification": ("geometry_dimensions_health", "include_render", "health_only"),
    "api_usage": ("economical", "balanced", "thorough"),
}
DEFAULTS = {key: values[0] for key, values in OPTIONS.items()}
TEMPLATE_URL = re.compile(
    r"https://cad\.onshape\.com/documents/([a-f0-9]{24})/w/([a-f0-9]{24})/e/([a-f0-9]{24})"
)
STUDIO = re.compile(
    r"https://cad\.onshape\.com/documents/[a-f0-9]{24}/v/[a-f0-9]{24}/e/[a-f0-9]{24}"
)
INTERVIEW = [
    (
        "What units and fastener standards do you use, and how do you make most parts?",
        ["units", "fasteners", "manufacturing"],
    ),
    (
        "How do you like to constrain sketches and control dimensions?",
        ["sketches", "constraints", "variables"],
    ),
    (
        "Which features should I use for holes and other operations? Any reusable tools?",
        ["holes", "modeling", "custom_features"],
    ),
    (
        "How should I name parts, tabs and features? How should I handle existing names?",
        ["part_names", "studio_names", "feature_names", "existing_names"],
    ),
    (
        "Which drawing template should I use? The default is ANSI A landscape in your units.",
        ["drawing_template"],
    ),
    (
        "How much verification should I do, and how carefully should I conserve API calls?",
        ["verification", "api_usage"],
    ),
]
ACTIVE = ContextVar("openvertex_preferences", default=None)


def profile_path(root, document=None):
    if document is None:
        return Path(root) / "preferences" / "personal.json"
    if not re.fullmatch("[0-9a-f]{24}", document):
        raise InputError("Use the 24-character Onshape document ID.")
    key = hashlib.sha256(document.encode()).hexdigest()
    return Path(root) / "preferences" / f"document-{key}.json"


def validate(data, *, patch=False):
    if not isinstance(data, dict):
        raise InputError("Expected a JSON object.")
    for key, value in data.items():
        if key not in OPTIONS and key not in ("custom_features", "drawing_template"):
            raise InputError("Unknown preference. Request the preference options.")
        if value is None and patch:
            continue
        if key == "drawing_template":
            if not isinstance(value, str) or not TEMPLATE_URL.fullmatch(value):
                raise InputError("Use an Onshape workspace tab URL for the drawing template.")
        elif key == "custom_features":
            if (
                not isinstance(value, dict)
                or len(value) > 25
                or not all(
                    re.fullmatch("[a-z][a-z0-9_]{0,49}", name)
                    and isinstance(url, str)
                    and STUDIO.fullmatch(url)
                    for name, url in value.items()
                )
            ):
                raise InputError("Use short snake_case names and versioned Feature Studio URLs.")
        elif value not in OPTIONS[key]:
            raise InputError(f"Invalid choice for {key}. Choose from {OPTIONS[key]}.")
    return data


def load(path):
    try:
        if path.is_symlink():
            raise InputError("Refusing a linked CAD profile.")
        return validate(json.loads(path.read_text()))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, InputError):
        raise InputError(
            "Cannot read CAD profile. Check it before modeling or resetting."
        ) from None


def effective(root, document=None):
    values = {**DEFAULTS, **load(profile_path(root))}
    if document:
        values.update(load(profile_path(root, document)))
    return values


def save(root, patch, document=None):
    path = profile_path(root, document)
    validate(patch, patch=True)
    values = {**load(path), **patch}
    values = {k: v for k, v in values.items() if v is not None}
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        name = Path(tmp.name)
    try:
        name.write_text(json.dumps(values, indent=2, sort_keys=True) + "\n")
        os.replace(name, path)
    finally:
        name.unlink(missing_ok=True)


@contextmanager
def for_call(pilot, document):
    if not pilot:
        yield
        return
    if not pilot.full:
        if document is not None and document != pilot.target.document_id:
            raise InputError("Outside the approved document.")
        document = pilot.target.document_id
    root = Path(pilot.ledger.path).parent
    # Some diagnostic and test calls use short IDs. They never select a project profile.
    if document and not re.fullmatch("[a-f0-9]{24}", document):
        document = None
    values = effective(root, document)
    if not pilot.full:
        values.pop("custom_features", None)
        values.pop("drawing_template", None)
    token = ACTIVE.set(values)
    try:
        yield
    finally:
        ACTIVE.reset(token)


def main():
    from .agent_setup import ROOT

    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action", choices=["show", "save", "reset", "options"], default="show", nargs="?"
    )
    parser.add_argument("--document")
    args = parser.parse_args()
    if args.action == "options":
        print(
            json.dumps(
                {
                    "defaults": DEFAULTS,
                    "choices": OPTIONS,
                    "interview": [{"prompt": q, "fields": keys} for q, keys in INTERVIEW],
                    "drawing_template": "DWT workspace tab URL. Default is ANSI A landscape.",
                    "custom_features": "Map snake_case tasks to versioned Feature Studio URLs",
                }
            )
        )
        return
    try:
        path = profile_path(ROOT, args.document)
        if args.action == "save":
            save(ROOT, json.load(sys.stdin), args.document)
        elif args.action == "reset":
            path.unlink(missing_ok=True)
        print(
            json.dumps(
                {
                    "scope": "document" if args.document else "personal",
                    "configured": path.exists(),
                    "overrides": load(path),
                    "effective": effective(ROOT, args.document),
                }
            )
        )
    except InputError as exc:
        parser.error(str(exc))
    except (OSError, ValueError):
        parser.error("Cannot process preferences. Check JSON and local file permissions.")


if __name__ == "__main__":
    main()
