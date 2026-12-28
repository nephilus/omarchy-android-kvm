"""Read or change the daemon's top-level android-edge without reformatting TOML."""

import os
from pathlib import Path
import re
import sys
import tempfile
import tomllib


EDGES = ("left", "right", "top", "bottom")


def position(path, edge=None):
    path = path.resolve()
    text = path.read_bytes().decode() if path.exists() else ""
    config = tomllib.loads(text)
    current = config.get("android-edge", "right")
    if current not in EDGES or (edge is not None and edge not in EDGES):
        raise ValueError("Invalid phone position")
    if edge is None or edge == current:
        return current

    if "android-edge" in config:
        text = re.sub(
            r'''(?m)^([ \t]*["']?android-edge["']?[ \t]*=[ \t]*)(["'])\w+\2''',
            rf'\g<1>\2{edge}\2', text, count=1,
        )
    else:
        newline = "\r\n" if "\r\n" in text else "\n"
        text = f'android-edge = "{edge}"{newline}{text}'

    # A matching line could be inside a multiline string. Never change other data.
    if tomllib.loads(text) != config | {"android-edge": edge}:
        raise ValueError("Could not safely update android-edge")

    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    try:
        with tmp:
            tmp.write(text.encode())
        os.replace(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)
    return edge


if __name__ == "__main__":
    base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    print(position(base / "android-kvm/config.toml", *sys.argv[1:]))
