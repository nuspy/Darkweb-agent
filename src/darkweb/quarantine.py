"""The folder for everything downloaded from the dark web. Nothing in it is opened or run by this package; each file has a record of where it came from."""
from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path
from typing import Any, Dict, List

_UNSAFE = re.compile(r"[^A-Za-z0-9._-]+")
MAX_NAME = 80


class Quarantine:
    def __init__(self, root: Path) -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def safe_name(name: str) -> str:
        """A file name with no folder, no leading dot and only plain characters; a name that has nothing left becomes `file`."""
        base = _UNSAFE.sub("_", Path(str(name).replace("\\", "/")).name).strip("._")
        return (base or "file")[:MAX_NAME]

    def store(self, name: str, data: bytes, url: str, kind: str = "download") -> Path:
        """Keeps `data` under a safe name that carries its hash, beside a record (`<file>.json`) of the address, the time and the hash. The file is never made executable."""
        digest = hashlib.sha256(data).hexdigest()
        path = self.root / f"{digest[:12]}-{self.safe_name(name)}.quarantined"
        path.write_bytes(data)
        record = {"url": url, "kind": kind, "name": str(name)[:200], "sha256": digest, "size": len(data), "time": int(time.time())}
        Path(str(path) + ".json").write_text(json.dumps(record, indent=1), encoding="utf-8")
        return path

    def list(self) -> List[Dict[str, Any]]:
        out = []
        for meta in sorted(self.root.glob("*.quarantined.json")):
            try:
                out.append({**json.loads(meta.read_text(encoding="utf-8")), "path": str(meta)[: -len(".json")]})
            except (OSError, ValueError):
                continue
        return out
