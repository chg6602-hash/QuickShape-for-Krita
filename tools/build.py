"""Reproducible source package; exercise Krita's own ZIP importer when present."""

import argparse
import builtins
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(output):
    root = Path(__file__).resolve().parents[1]
    source = root / "src"
    output.mkdir(parents=True, exist_ok=True)
    files = sorted(
        p
        for p in source.rglob("*")
        if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"
    )
    for path in source.rglob("*.py"):
        compile(path.read_text(encoding="utf8"), str(path.relative_to(root)), "exec")
    subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", str(root / "tests"), "-q"],
        check=True,
    )
    manifest = {p.relative_to(source).as_posix(): digest(p) for p in files}
    archive = output / "QuickShape-for-Krita-Install.zip"
    # Fixed timestamps and ordering keep rebuilding the same sources reproducible.
    entries = {"tingbi/": b""}
    entries.update({p.relative_to(source).as_posix(): p.read_bytes() for p in files})
    entries.update(
        {
            name: (root / name).read_bytes()
            for name in ("LICENSE", "README.zh-CN.txt", "SOURCE-NOTES.zh-CN.txt")
        }
    )
    with zipfile.ZipFile(
        archive, "w", zipfile.ZIP_DEFLATED, compresslevel=9
    ) as package:
        for name, data in sorted(entries.items()):
            info = zipfile.ZipInfo(name, (2026, 12, 5, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = (0o40755 if name.endswith("/") else 0o100644) << 16
            package.writestr(info, data)
    with zipfile.ZipFile(archive) as package:
        assert package.testzip() is None
        assert package.getinfo("tingbi/").is_dir()
        assert not any(
            "quick_shape" in name or name.endswith(".pyc")
            for name in package.namelist()
        )
    report = {
        "module": "tingbi",
        "archive": archive.name,
        "sha256": digest(archive),
        "bytes": archive.stat().st_size,
        "compiled_modules": len(list(source.rglob("*.py"))),
        "files": manifest,
        "fresh_import": None,
        "overwrite_import": None,
    }
    importer_path = Path(
        "C:/Program Files/Krita (x64)/share/krita/pykrita/plugin_importer/plugin_importer.py"
    )
    if importer_path.exists():
        previous = getattr(builtins, "i18n", None)
        builtins.i18n = lambda text: text
        try:
            spec = importlib.util.spec_from_file_location(
                "krita_zip_importer", importer_path
            )
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            with tempfile.TemporaryDirectory(prefix="tingbi-import-") as temporary:
                destination = Path(temporary).resolve()
                overwrites = []
                importer = module.PluginImporter(
                    str(archive),
                    str(destination),
                    lambda info: overwrites.append(info["name"]) or True,
                )
                found = importer.get_plugin_info()
                assert len(found) == 1 and found[0]["name"] == "tingbi"
                for attempt in (0, 1):
                    assert len(importer.import_all()) == 1
                    for name, sha in manifest.items():
                        folder = "actions" if name.endswith(".action") else "pykrita"
                        assert digest(destination / folder / name) == sha, name
                assert overwrites == ["tingbi"]
                importer.archive.close()
                report.update(fresh_import=True, overwrite_import=True)
        finally:
            if previous is None:
                del builtins.i18n
            else:
                builtins.i18n = previous
    (output / "QuickShape-安装验证.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8"
    )
    (output / "停笔成型-安装说明.txt").write_bytes(
        (root / "README.zh-CN.txt").read_bytes()
    )
    print(
        json.dumps(
            {k: v for k, v in report.items() if k != "files"}, ensure_ascii=False
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    build(parser.parse_args().output.resolve())
