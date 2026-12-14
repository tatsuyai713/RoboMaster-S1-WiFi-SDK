"""Local Python projects for the Lab editor. Never execute source on the PC."""
from __future__ import annotations

import ast
from datetime import datetime
import ntpath
from pathlib import Path, PureWindowsPath
import re
import secrets
from tempfile import NamedTemporaryFile
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

from .program import LabProgramIdentity, build_lab_bridge_dsp, parse_lab_dsp_metadata


def validate_source(source: str) -> None:
    try:
        tree = ast.parse(source, feature_version=(3, 6))
        compile(tree, "<Lab>", "exec")
    except SyntaxError as exc:
        raise ValueError(f"Line {exc.lineno}: {exc.msg}") from exc


def read_project(dsp: str) -> tuple[LabProgramIdentity, str]:
    guid, sign, title = parse_lab_dsp_metadata(dsp)
    root = ET.fromstring(dsp)
    if root.findtext("attribute/code_type") != "python":
        raise ValueError("Only Python DSP files are supported")
    if not re.fullmatch("[0-9a-f]{48}", guid + sign):
        raise ValueError("Invalid DSP identity")
    source = root.findtext("code/python_code") or ""
    return LabProgramIdentity(guid, sign, title, 0x21, 0x2D), source


class ProjectStore:
    def __init__(self, directory: Path):
        self.directory = directory

    def path(self, name: str) -> Path:
        reserved = ntpath.isreserved(name) if hasattr(ntpath, "isreserved") else PureWindowsPath(name).is_reserved()
        if (not name.strip() or name != name.strip() or len(name) > 64 or name.endswith(".")
                or re.search(r'[<>:"/\\|?*\x00-\x1f]', name) or reserved):
            raise ValueError("Enter a valid file name (1–64 characters, without a path).")
        path = self.directory / (name + ".dsp")
        if path.is_symlink():
            raise ValueError("Linked files cannot be managed by the editor")
        return path

    def names(self) -> list[str]:
        return sorted((p.stem for p in self.directory.glob("*.dsp")
                       if p.is_file() and not p.is_symlink()), key=str.casefold)

    def load(self, name: str) -> str:
        return self.path(name).read_bytes().decode("utf-8-sig")

    def save(self, name: str, source: str, *, overwrite: bool = False) -> None:
        path = self.path(name)
        validate_source(source)
        self.directory.mkdir(parents=True, exist_ok=True)
        now = datetime.now()
        values = dict(title=escape(name), guid=secrets.token_hex(16), sign=secrets.token_hex(8),
                      creation_date=now.strftime("%Y/%m/%d"), modify_time=now.strftime("%m/%d/%Y %I:%M:%S %p"))
        if path.exists():
            if not overwrite:
                raise FileExistsError(path)
            original = self.load(name)
            values["guid"] = read_project(original)[0].guid
            values["creation_date"] = escape(ET.fromstring(original).findtext("attribute/creation_date") or values["creation_date"])
        dsp, _ = build_lab_bridge_dsp(python_code=source)
        header, code = dsp.split("<code>", 1)
        for key, value in values.items():
            header = re.sub(f"<{key}>.*?</{key}>", lambda _: f"<{key}>{value}</{key}>", header, count=1)
        dsp = header + "<code>" + code
        read_project(dsp)
        with NamedTemporaryFile(dir=self.directory, delete=False) as temp:
            temporary = Path(temp.name)
        try:
            temporary.write_bytes(dsp.encode("utf-8"))
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)

    def delete(self, name: str) -> None:
        self.path(name).unlink()
