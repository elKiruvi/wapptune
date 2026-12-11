"""Prueba el manifiesto, el modo offline y la máscara sin descargar pesos."""

from hashlib import sha256
from pathlib import Path

import pytest

from wapptune.training.base_model import (
    ModelBlocked,
    PublicFile,
    file_verified,
    model_spec,
    require_offline,
)
from wapptune.training.benchmark import answer_labels


def test_manifest_pins_license_and_only_safetensors() -> None:
    spec = model_spec()
    assert len(spec["revision"]) == 40
    assert spec["license"] == "Apache-2.0"
    assert "LICENSE" in spec["files"]
    assert {name for name in spec["files"] if name.startswith("model.")} == {"model.safetensors"}


def test_checksum_and_permissions(tmp_path: Path) -> None:
    file = tmp_path / "archivo"
    contents = b"Datos publicos sinteticos."
    expected: PublicFile = {"bytes": len(contents), "sha256": sha256(contents).hexdigest()}
    file.touch(mode=0o600)
    file.write_bytes(contents)
    assert file_verified(file, expected)
    file.chmod(0o644)
    assert not file_verified(file, expected)


def test_offline_rejects_external_network(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("socket.if_nameindex", lambda: [(1, "lo"), (2, "eth0")])
    with pytest.raises(ModelBlocked, match="red aislado"):
        require_offline()


def test_answer_labels_exclude_context_and_require_intact_answer() -> None:
    assert answer_labels([11, 12], [11, 12, 16, 17, 0], 5, 17) == [-100, -100, 16, 17, -100]
    with pytest.raises(ModelBlocked, match="truncar"):
        answer_labels([11, 12], [11, 12, 16, 17], 3, 17)
    with pytest.raises(ModelBlocked, match="frontera"):
        answer_labels([11, 12], [10, 12, 16, 17], 4, 17)
    with pytest.raises(ModelBlocked, match="cierre"):
        answer_labels([11, 12], [11, 12, 16], 4, 17)
