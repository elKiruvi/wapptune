"""Declaración local y revocable de autorización para la pareja P1/P2."""

from datetime import UTC, datetime
from typing import TypedDict

from wapptune.security.paths import UnsafePath
from wapptune.security.private import read_json, write_json

RECORD = "autorizacion.json"
POLICY_VERSION = "1.0"


class Consent(TypedDict):
    policy: str
    participants: list[str]
    scope: str
    processing: bool
    training: bool
    simulation: bool
    registered_at: str
    revoked_at: str | None


def load_consent(directory: int) -> Consent | None:
    """Rechaza registros incompletos o de otra política; nunca los reinterpreta."""
    try:
        data = read_json(directory, RECORD)
    except FileNotFoundError:
        return None
    match data:
        case {
            "policy": "1.0",
            "participants": ["P1", "P2"],
            "scope": "una_conversacion",
            "processing": bool(processing),
            "training": bool(training),
            "simulation": bool(simulation),
            "registered_at": str(registered_at),
            "revoked_at": str() | None as revoked_at,
        }:
            for value in (registered_at, revoked_at):
                if value is not None and datetime.fromisoformat(value).utcoffset() is None:
                    raise UnsafePath("La fecha del consentimiento no es válida.")
            return Consent(
                policy=POLICY_VERSION,
                participants=["P1", "P2"],
                scope="una_conversacion",
                processing=processing,
                training=training,
                simulation=simulation,
                registered_at=registered_at,
                revoked_at=revoked_at,
            )
        case _:
            raise UnsafePath("El consentimiento está incompleto o usa otra política.")


def require_consent(directory: int) -> None:
    record = load_consent(directory)
    if record is None or record["revoked_at"] is not None or not record["processing"]:
        raise UnsafePath("Falta autorización vigente de procesamiento de P1 y P2.")


def register(directory: int, *, training: bool, simulation: bool) -> None:
    """Registra procesamiento y dos autorizaciones futuras optativas e independientes."""
    load_consent(directory)
    record = Consent(
        policy=POLICY_VERSION,
        participants=["P1", "P2"],
        scope="una_conversacion",
        processing=True,
        training=training,
        simulation=simulation,
        registered_at=datetime.now(UTC).isoformat(),
        revoked_at=None,
    )
    write_json(directory, RECORD, record, replace=True)


def revoke(directory: int) -> None:
    """Revoca sin borrar conversaciones ni artefactos anteriores."""
    record = load_consent(directory)
    if record is None:
        raise UnsafePath("No hay consentimiento registrado.")
    if record["revoked_at"] is None:
        record["revoked_at"] = datetime.now(UTC).isoformat()
        write_json(directory, RECORD, record, replace=True)
