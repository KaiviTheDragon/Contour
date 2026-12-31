"""Install the Contour Pen plugin into Krita for the current Windows user."""

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
PLUGIN = BASE / "krita_plugin"
SHARED = BASE / "src" / "contour"
NAME = "contour_pen"


def copy_plugin(target):
    """Assemble the plugin package from its own and shared files in target/contour_pen."""
    files = {p.name: p for p in (PLUGIN / NAME).iterdir() if p.suffix in (".py", ".pyd")}
    for name in ("pen_response.py", "assist.py", "device.py", "canvas_link.py"):
        files[name] = SHARED / "core" / name
    for path in (SHARED / "devices").glob("*.json"):
        files[f"devices/{path.name}"] = path
    dest = target / NAME
    (dest / "devices").mkdir(parents=True, exist_ok=True)
    for name, source in files.items():
        data = source.read_bytes()
        if source.suffix == ".py":
            compile(data, name, "exec")
        if not (dest / name).exists() or (dest / name).read_bytes() != data:
            shutil.copyfile(source, dest / name)
    for old in ("bosto.py", "response.py"):  # Module names used before 0.8.
        (dest / old).unlink(missing_ok=True)
    return dest


def enable(raw):
    """Return the contents of kritarc with the plugin switched on."""
    newline = b"\r\n" if b"\r\n" in raw else b"\n"
    entry = b"enable_contour_pen=true"
    section = re.search(rb"(?m)^\[python\]\r?$", raw)
    if not section:
        return raw + newline + b"[python]" + newline + entry + newline
    pos = raw.find(b"\n", section.start())
    if pos < 0:
        return raw + newline + entry + newline
    end = raw.find(b"\n[", pos)
    end = len(raw) if end < 0 else end
    if re.search(rb"(?m)^enable_contour_pen=", raw[pos:end]):
        body = re.sub(rb"(?m)^enable_contour_pen=[^\r\n]*", entry, raw[pos:end])
        return raw[:pos] + body + raw[end:]
    return raw[:pos] + newline + entry + raw[pos:]


def krita_running():
    result = subprocess.run(
        ["tasklist", "/FI", "IMAGENAME eq krita.exe", "/NH"], capture_output=True, check=True
    )
    return b"krita.exe" in result.stdout.lower()


def main():
    if krita_running():
        sys.exit("Закройте Krita и запустите установку ещё раз.")
    resource = Path(os.environ["APPDATA"]) / "krita" / "pykrita"
    config = Path(os.environ["LOCALAPPDATA"]) / "kritarc"
    if not config.exists():
        sys.exit("Настройки Krita не найдены. Один раз запустите и закройте Krita.")
    dest = copy_plugin(resource)
    shutil.copyfile(PLUGIN / f"{NAME}.desktop", resource / f"{NAME}.desktop")
    raw = config.read_bytes()
    changed = enable(raw)
    if raw != changed:
        backup = config.with_name("kritarc.before-contour")
        if not backup.exists():
            backup.write_bytes(raw)
        tmp = config.with_name("kritarc.contour.tmp")
        tmp.write_bytes(changed)
        if config.read_bytes() != raw:
            raise RuntimeError("Krita settings changed, retry.")
        tmp.replace(config)
    print("Установлено:", dest)


if __name__ == "__main__":
    main()
