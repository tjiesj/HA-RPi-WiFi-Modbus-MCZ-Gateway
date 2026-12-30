"""Maak alleen een lokaal installatiearchief voor de publieke HA-integratie."""
from hashlib import sha256
import json
from pathlib import Path
import re
import struct
import zipfile

ROOT = Path(__file__).resolve().parents[1]
DOMAIN = "mcz_regelaar"
PREFIX = f"custom_components/{DOMAIN}/"
FILES = {
    "__init__.py", "config_flow.py", "control.py", "climate.py", "number.py", "select.py",
    "binary_sensor.py", "diagnostics.py", "sensor.py", "startproef.py", "settings.py", "switch.py", "manifest.json", "strings.json", "services.yaml",
    "translations/en.json", "translations/nl.json", "brand/icon.png",
}


def validate(root):
    components = root / "custom_components"
    if [p.name for p in components.iterdir() if p.is_dir() and p.name != "__pycache__"] != [DOMAIN]:
        raise ValueError("Verwacht één integratiemap")
    folder = root / PREFIX
    if folder.resolve() != folder.absolute():
        raise ValueError("Afwijkende integratiemap")
    paths = {}
    for path in folder.rglob("*"):
        if path.is_symlink() or path.resolve() != path.absolute():
            raise ValueError("Geen koppelingen in het pakket")
        if path.is_dir() or "__pycache__" in path.parts:
            continue
        key = path.relative_to(folder).as_posix()
        if key not in FILES:
            raise ValueError(f"Onverwacht bestand in integratiemap: {key}")
        data = path.read_bytes()
        if key.endswith(".py"):
            compile(data, key, "exec")
        if key.endswith(".json"):
            json.loads(data)
        paths[key] = data if key.endswith(".png") else data.replace(b"\r\n", b"\n")
    if FILES != paths.keys():
        raise ValueError(f"Ontbrekende bestanden: {sorted(FILES - paths.keys())}")
    license_text = (root / "LICENSE").read_bytes().replace(b"\r\n", b"\n")
    if b"Copyright (c) 2026 tjiesj" not in license_text:
        raise ValueError("MIT-licentie ontbreekt")
    paths["LICENSE"] = license_text
    manifest = json.loads(paths["manifest.json"])
    hacs = json.loads((root / "hacs.json").read_bytes())
    if not (manifest["domain"] == DOMAIN and manifest["name"] == hacs["name"]
            and manifest["name"].strip() and manifest["config_flow"] is True
            and "mqtt" in manifest["dependencies"] and manifest["codeowners"]
            and all(manifest[k].startswith("https://") for k in ("documentation", "issue_tracker"))
            and re.fullmatch(r"\d+\.\d+\.\d+(?:(?:a|b|rc)\d+)?", manifest["version"])):
        raise ValueError("Manifest wijkt af van het distributieprofiel")
    icon = paths["brand/icon.png"]
    if icon[:8] != b"\x89PNG\r\n\x1a\n" or icon[16:24] != struct.pack(">II", 256, 256):
        raise ValueError("Verwacht een PNG van 256 bij 256")
    return manifest["version"], paths


def build(root=ROOT):
    version, files = validate(root)
    out = root / "dist"
    out.mkdir(exist_ok=True)
    target = out / f"{DOMAIN}-{version}.zip"
    with zipfile.ZipFile(target, "w") as archive:
        for name, data in sorted(files.items()):
            info = zipfile.ZipInfo(PREFIX + name)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED)
    with zipfile.ZipFile(target) as archive:
        if archive.namelist() != [PREFIX + name for name in sorted(files)] or any(
                archive.read(PREFIX + key) != data for key, data in files.items()):
            raise ValueError("ZIP-inhoud wijkt af")
    digest = sha256(target.read_bytes()).hexdigest()
    target.with_suffix(".zip.sha256").write_bytes(f"{digest}  {target.name}\n".encode())
    return target


if __name__ == "__main__":
    print(build())
