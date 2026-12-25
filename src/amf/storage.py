from hashlib import sha256
from pathlib import Path

from amf.config import get_settings


class ArtifactStorage:
    def __init__(self, root: str | None = None) -> None:
        settings = get_settings()
        self.root = Path(root or getattr(settings, "artifact_root", "/tmp/amf-artifacts"))
        self.root.mkdir(parents=True, exist_ok=True)

    def put(self, object_key: str, content: bytes) -> dict:
        key = object_key.strip().replace("\\", "/").lstrip("/")
        if ".." in Path(key).parts:
            raise ValueError("Object key contains invalid path traversal")
        target = self.root.joinpath(*key.split("/"))
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        return {
            "object_key": key,
            "size_bytes": len(content),
            "sha256": sha256(content).hexdigest(),
        }

    def get(self, object_key: str) -> bytes:
        key = object_key.strip().replace("\\", "/").lstrip("/")
        if ".." in Path(key).parts:
            raise ValueError("Object key contains invalid path traversal")
        target = self.root.joinpath(*key.split("/"))
        if not target.is_file():
            raise FileNotFoundError(object_key)
        return target.read_bytes()

    def verify(self, object_key: str, expected_sha256: str) -> bool:
        content = self.get(object_key)
        return sha256(content).hexdigest().lower() == expected_sha256.lower()
