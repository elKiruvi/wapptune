"""Verifica los comandos reales con rutas temporales y recursos sintéticos."""

import json
import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from wapptune.ingestion.formats import ImportIssue
from wapptune.ingestion.importer import (
    ImportOptions,
    ingest,
    inventory,
    load_participants,
    save_participants,
)
from wapptune.ingestion.parser import Participants
from wapptune.security.paths import UnsafePath, open_directory, open_private_root
from wapptune.security.private import read_file, write_json
from wapptune.security.sandbox import run_private

REGISTER = ("consent", "register", "--confirm-p1", "--confirm-p2", "--accept-policy")
P1, P2 = "Sonda Coral", "Nube Izar"
NAMES = json.dumps({"P1": [P1], "P2": [P2]})


def chat(*rows: tuple[int, str, str]) -> bytes:
    lines = [f"23/5/25, 09:{minute:02} - {actor}: {text}" for minute, actor, text in rows]
    return "\ufeff".encode() + "\r\n".join(lines).encode()


def put(directory: Path, name: str, data: bytes) -> Path:
    path = directory / name
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(data)
    return path


@pytest.fixture
def cli(tmp_path: Path) -> tuple[Path, Callable[..., subprocess.CompletedProcess[str]]]:
    root = tmp_path / "privado-sintetico"

    def run(
        *args: str, data: str | None = None, in_agent: bool = False
    ) -> subprocess.CompletedProcess[str]:
        env = {"PATH": os.defpath, "WAPPTUNE_PRIVATE_DIR": str(root)}
        if in_agent:
            env["OPENCODE_SESSION_ID"] = "sintetico"
        return subprocess.run(  # noqa: S603
            [sys.executable, "-I", "-m", "wapptune.cli", *args],
            input=data,
            env=env,
            capture_output=True,
            encoding="utf-8",
            timeout=15,
            check=False,
        )

    return root, run


def can_isolate() -> bool:
    executable = shutil.which("bwrap")
    if not executable:
        return False
    help_text = subprocess.run(  # noqa: S603
        [executable, "--help"],
        capture_output=True,
        check=False,
        timeout=5,
    )
    if b"--bind-fd" not in help_text.stdout:
        return False
    result = subprocess.run(  # noqa: S603
        [
            executable,
            "--unshare-net",
            "--ro-bind",
            "/usr",
            "/usr",
            "--symlink",
            "usr/lib",
            "/lib",
            "--symlink",
            "usr/lib64",
            "/lib64",
            "/usr/bin/true",
        ],
        capture_output=True,
        check=False,
        timeout=5,
    )
    return result.returncode == 0


def ok(result: subprocess.CompletedProcess[str]) -> str:
    assert result.returncode == 0, result.stdout + result.stderr
    return result.stdout


def test_init_idempotent_refuses_agent_and_direct_worker(
    cli: tuple[Path, Callable[..., subprocess.CompletedProcess[str]]],
) -> None:
    root, run = cli
    assert "OpenCode" in run("init-private", in_agent=True).stderr
    assert not root.exists()
    assert "aislamiento" in run("_private", "consent", "status").stdout
    ok(run("init-private"))
    ok(run("init-private"))
    assert root.stat().st_mode & 0o777 == 0o700
    assert (root / "data/01_raw").stat().st_mode & 0o777 == 0o700
    assert run("consent", "register", "--confirm-p1").returncode == 1


def test_sandbox_consent_and_ingestion_roundtrip(
    cli: tuple[Path, Callable[..., subprocess.CompletedProcess[str]]],
) -> None:
    if not can_isolate():
        pytest.skip("El runner no admite Bubblewrap con espacio de red propio.")
    root, run = cli
    ok(run("init-private"))
    raw = root / "data/01_raw"
    text = "Parece: nieve 👩🏽‍🚀 🇦🇶\r\n¡Mirá!"
    data = chat((2, P1, text), (1, P2, "Sticker omitido"), (1, P2, "Sticker omitido"))
    original = put(raw, "muestra.txt", data)
    missing = run("data", "inspect", "muestra.txt")
    assert missing.returncode == 1 and "autorización" in missing.stdout
    ok(run(*REGISTER))
    inspected = json.loads(ok(run("data", "inspect", "muestra.txt")))
    assert inspected["participantes"] == 2 and inspected["asignacion_confirmada"] is False
    assert run("data", "ingest", "muestra.txt").returncode == 1
    ok(run("data", "participants", data=NAMES))

    overlap = chat((1, P2, "Sticker omitido"), (3, P1, "Hasta mañana"))
    put(raw, "solapada.txt", overlap)
    put(raw, "copia.txt", data)
    ingested = json.loads(ok(run("data", "ingest", "muestra.txt", "copia.txt", "solapada.txt")))
    assert ingested == {"registros": 5, "archivos_repetidos": 1}
    summary = json.loads(ok(run("data", "status")))
    assert summary == {"lotes": 1, "archivos": 2, "registros": 5}
    intermediate = root / "data/02_intermediate"
    [result] = intermediate.glob("*.jsonl")
    rows = [json.loads(line) for line in result.read_text().splitlines()]
    assert rows[0]["content"] == text and rows[0]["multiline"]
    assert rows[1]["message_type"] == rows[2]["message_type"] == "sticker"
    assert rows[1]["message_id"] != rows[2]["message_id"]
    assert rows[3]["source_id"] != rows[2]["source_id"]
    [report] = (root / "reports").glob("lote-*.json")
    report_text = report.read_text()
    assert json.loads(report_text)["files"][0]["counts"]["chronological_jumps"] == 1
    assert P1 not in report_text and "muestra" not in report_text
    assert all(path.stat().st_mode & 0o777 == 0o600 for path in (original, report, result))
    assert original.read_bytes() == data
    assert json.loads(ok(run("data", "ingest", "copia.txt")))["archivos_repetidos"] == 1
    put(raw, "concurrente.txt", chat((4, P1, "entrada adicional")))
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: run("data", "ingest", "concurrente.txt"), range(2)))
    assert sorted(json.loads(ok(result))["registros"] for result in results) == [0, 1]
    assert json.loads(ok(run("data", "status")))["registros"] == 6
    blocked = run("data", "participants", data=json.dumps({"P2": [P1], "P1": [P2]}))
    assert blocked.returncode == 1 and "reasignar" in blocked.stdout
    ok(run("data", "participants", data=json.dumps({"P1": [P1, "Sonda Nueva"], "P2": [P2]})))
    ok(run("consent", "revoke"))
    assert "revocado" in ok(run("consent", "status"))
    assert run("data", "ingest", "muestra.txt").returncode == 1
    assert original.read_bytes() == data


@pytest.mark.parametrize(
    "case",
    [
        "traversal",
        "sufijo",
        "symlink",
        "hardlink",
        "modo",
        "binario",
        "grande",
        "tercero",
        "unico",
        "desconocido",
    ],
)
def test_input_failure_never_commits_partial_batch(
    cli: tuple[Path, Callable[..., subprocess.CompletedProcess[str]]],
    case: str,
) -> None:
    root, run = cli
    ok(run("init-private"))
    raw = root / "data/01_raw"
    good = chat((2, P1, "dato sintético"), (3, P2, "río sintético"))
    put(raw, "bueno.txt", good)
    name = "segundo.txt"
    limit = 4096
    if case == "traversal":
        name = "../secreto.txt"
    elif case == "sufijo":
        name = "archivo.zip"
    elif case == "symlink":
        (raw / name).symlink_to("bueno.txt")
    elif case == "hardlink":
        target = put(raw, "destino.txt", "no debería leerse".encode())
        os.link(target, raw / name)
    elif case == "modo":
        put(raw, name, good).chmod(0o644)
    elif case == "binario":
        put(raw, name, b"PK\x03\x04")
    elif case == "grande":
        put(raw, name, b"X" * (limit + 1))
    elif case == "tercero":
        put(raw, name, chat((2, "Tercera Sonda", "texto no visible")))
    elif case == "desconocido":
        put(raw, name, b"23/5/25" + b", 09:00 - notificacion inventada")
    else:
        put(raw, name, chat((2, P1, "solo un interlocutor")))
    files = [name] if case == "unico" else ["bueno.txt", name]
    with (
        open_private_root(raw) as raw_fd,
        open_private_root(root / "tmp") as temp_fd,
        open_private_root(root / "data/02_intermediate") as output_fd,
        open_private_root(root / "reports") as reports_fd,
        pytest.raises((ImportIssue, OSError, UnsafePath)),
    ):
        ingest(
            raw_fd,
            temp_fd,
            output_fd,
            reports_fd,
            ImportOptions(files, limit=limit),
            {P1: "P1", P2: "P2"},
        )
    assert list((root / "data/02_intermediate").iterdir()) == []
    [rejection] = (root / "reports").glob("rechazo-*.json")
    rejected = rejection.read_text()
    assert "texto no visible" not in rejected and "segundo" not in rejected


def test_interrupted_publication_does_not_count_as_commit(
    cli: tuple[Path, Callable[..., subprocess.CompletedProcess[str]]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root, run = cli
    ok(run("init-private"))
    raw = root / "data/01_raw"
    put(raw, "a.txt", chat((2, P1, "uno"), (3, P2, "dos")))

    def fail_marker(directory: int, name: str, value: object) -> None:
        if name.startswith("lote-") and isinstance(value, dict) and "sha256" in value:
            raise OSError("fallo sintético")
        write_json(directory, name, value)

    monkeypatch.setattr("wapptune.ingestion.importer.write_json", fail_marker)
    with (
        open_private_root(root) as root_fd,
        open_directory(root_fd, "data") as data_fd,
        open_directory(data_fd, "01_raw") as raw_fd,
        open_directory(root_fd, "tmp") as temp_fd,
        open_directory(data_fd, "02_intermediate") as output_fd,
        open_directory(root_fd, "reports") as reports_fd,
    ):
        with pytest.raises(OSError, match="sintético"):
            ingest(
                raw_fd,
                temp_fd,
                output_fd,
                reports_fd,
                ImportOptions(["a.txt"]),
                {P1: "P1", P2: "P2"},
            )
        assert inventory(output_fd) == (0, set(), 0)
        monkeypatch.setattr("wapptune.ingestion.importer.write_json", write_json)
        options = ImportOptions(["a.txt"])
        aliases: Participants = {P1: "P1", P2: "P2"}
        report = ingest(raw_fd, temp_fd, output_fd, reports_fd, options, aliases)
        assert report["records"] == 2
        batches, _, records = inventory(output_fd)
        assert (batches, records) == (1, 2)
        assert ingest(raw_fd, temp_fd, output_fd, reports_fd, options, aliases)["repeated"] == 1
        with pytest.raises(UnsafePath):
            with read_file(raw_fd, "../a.txt"):
                pass


def test_confirmed_aliases_cannot_be_removed(
    cli: tuple[Path, Callable[..., subprocess.CompletedProcess[str]]],
) -> None:
    root, run = cli
    ok(run("init-private"))
    with open_private_root(root / "config") as config:
        assert load_participants(config) is None
        save_participants(config, {"P1": [P1], "P2": [P2]})
        save_participants(config, {"P1": [P1, "Sonda nueva"], "P2": [P2]})
        assert load_participants(config) == {P1: "P1", "Sonda nueva": "P1", P2: "P2"}
        with pytest.raises(UnsafePath, match="reasignar"):
            save_participants(config, {"P1": [P2], "P2": [P1]})


def test_launcher_fails_closed_when_bubblewrap_is_absent(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("WAPPTUNE_PRIVATE_DIR", str(tmp_path / "sin_crear"))
    monkeypatch.delenv("OPENCODE_SESSION_ID", raising=False)
    monkeypatch.setattr("wapptune.security.sandbox.shutil.which", lambda *a, **kw: None)
    with pytest.raises(UnsafePath, match="Bubblewrap no está disponible"):
        run_private(["data", "status"], {"data/02_intermediate": False})
    assert not (tmp_path / "sin_crear").exists()
