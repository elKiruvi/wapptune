"""Casos sintéticos construidos en memoria: formatos, registro y texto exacto."""

import io

import pytest

from wapptune.ingestion.formats import DateOrder, ImportIssue, detect
from wapptune.ingestion.importer import participants_from
from wapptune.ingestion.parser import Kind, classify, parse
from wapptune.security.paths import UnsafePath

ACTOR = "Sonda Coral 👩🏽‍🚀"
OTHER = "Izar Órbita"


def source(
    rows: list[tuple[str, str, str]], *, ios: bool = False, ending: str = "\n"
) -> io.StringIO:
    lines = [
        (f"\u200e[{date}, {clock}] {body}" if ios else f"{date}, {clock} - {body}")
        for date, clock, body in rows
    ]
    return io.StringIO(ending.join(lines), newline="")


@pytest.mark.parametrize(
    ("ios", "date", "clock", "order", "timestamp", "precision"),
    [
        (False, "23/05/2025", "18:30", "dmy", "2025-05-23T18:30:00", "minute"),
        (False, "5/23/25", "6:30 PM", "mdy", "2025-05-23T18:30:00", "minute"),
        (True, "23.5.25", "6:30:11\u202fp.\u00a0m.", "dmy", "2025-05-23T18:30:11", "second"),
        (True, "5-23-2025", "12:30:11 AM", "mdy", "2025-05-23T00:30:11", "second"),
    ],
)
def test_detect_export_variants(
    ios: bool,
    date: str,
    clock: str,
    order: DateOrder,
    timestamp: str,
    precision: str,
) -> None:
    text = source([(date, clock, f"{ACTOR}: ¿Probamos: otra vez?")], ios=ios)
    detected = detect(text)
    assert detected.platform == ("ios" if ios else "android") and detected.order == order
    text.seek(0)
    [(record, sender)] = parse(text, detected, {ACTOR: "P1", OTHER: "P2"})
    assert sender == ACTOR
    assert (record.timestamp, record.timestamp_precision) == (timestamp, precision)
    assert record.content == "¿Probamos: otra vez?"


def test_multiline_controls_and_original_sequence() -> None:
    sample = "¡Más! 🤩 👩🏽‍💻 ❤️ 🇦🇶 :-) \u200e\r\n23/5/2025 10:15: pista\r\nÚltima línea"
    text = source(
        [
            ("23/5/25", "09:20", f"{ACTOR}: {sample}"),
            ("23/5/25", "09:20", f"{OTHER}: repetición"),
            ("23/5/25", "09:20", f"{OTHER}: repetición"),
        ],
        ending="\r\n",
    )
    detected = detect(text)
    text.seek(0)
    records = [record for record, _ in parse(text, detected, {ACTOR: "P1", OTHER: "P2"})]
    assert records[0].content == sample and records[0].multiline
    assert [record.source_line for record in records] == [1, 4, 5]
    assert [record.source_sequence for record in records] == [1, 2, 3]
    assert records[1].timestamp == records[2].timestamp
    assert records[1].content == records[2].content


def test_dates_disambiguated_by_the_entire_file() -> None:
    first = ("4/5/25", "09:00", f"{ACTOR}: plan")
    text = source([first])
    with pytest.raises(ImportIssue, match="ambigua"):
        detect(text)
    text.seek(0)
    assert detect(text, "mdy").order == "mdy"
    assert detect(source([first, ("20/5/25", "09:11", f"{OTHER}: prueba")])).order == "dmy"


@pytest.mark.parametrize(
    ("date", "clock"),
    [
        ("29/2/25", "09:30"),
        ("13/14/25", "10:30"),
        ("23/05/25", "00:11 a.m."),
        ("23/05/25", "18:61"),
        ("23/05/25", "24:00"),
    ],
)
def test_rejects_invalid_date_or_hour(date: str, clock: str) -> None:
    with pytest.raises(ImportIssue, match="inválida"):
        detect(source([(date, clock, f"{ACTOR}: detalle")]))


def test_invalid_headers_and_changed_format() -> None:
    first = ("23/5/25", "09:00", f"{ACTOR}: antes")
    with pytest.raises(ImportIssue, match="Cambió"):
        detect(source([first, ("23-5-25", "09:30", f"{OTHER}: después")]))
    with pytest.raises(ImportIssue, match="plataforma"):
        detect(source([first]), platform="ios")
    with pytest.raises(ImportIssue, match="incompleto"):
        detect(source([first, ("23/5/25", "9:3", f"{OTHER}: después")]))


@pytest.mark.parametrize(
    ("text", "category"),
    [
        ("<Multimedia omitido>", Kind.OMITTED_MEDIA),
        ("sticker omitted", Kind.STICKER),
        ("\u200eimagen omitida", Kind.IMAGE),
        ("video omitido", Kind.VIDEO),
        ("audio omitted", Kind.AUDIO),
        ("<adjunto: nota.opus>", Kind.VOICE_NOTE),
        ("GIF omitido", Kind.GIF),
        ("documento omitido", Kind.DOCUMENT),
        ("You deleted this message", Kind.DELETED),
        ("Videollamada perdida", Kind.CALL),
        ("<attached: STK-lima.webp>", Kind.STICKER),
        ("Los mensajes y las llamadas están cifrados de extremo a extremo.", Kind.SYSTEM),
        ("Messages and calls are end-to-end encrypted.", Kind.SYSTEM),
        ("Miré la imagen omitida y vi otro sticker", Kind.TEXT),
    ],
)
def test_classifies_without_normalizing(text: str, category: Kind) -> None:
    assert classify(text) == category


def test_system_unknown_and_aliases() -> None:
    text = source(
        [
            ("23/5/25", "09:00", "Messages and calls are end-to-end encrypted."),
            ("23/5/25", "09:01", "Registro de fuente desconocida"),
            ("23/5/25", "09:02", f"{ACTOR}: ¿Lo viste?"),
            ("23/5/25", "09:03", "Sonda alterna: Todavía no"),
        ]
    )
    mapping = participants_from({"P1": [ACTOR, "Sonda alterna"], "P2": [OTHER]})
    detected = detect(text)
    text.seek(0)
    records = [message for message, _ in parse(text, detected, mapping)]
    assert [(record.speaker, record.message_type) for record in records] == [
        (None, Kind.SYSTEM),
        (None, Kind.UNKNOWN),
        ("P1", Kind.TEXT),
        ("P1", Kind.TEXT),
    ]
    text.seek(0)
    assert [candidate for _, candidate in parse(text, detected, None)] == [
        None,
        None,
        ACTOR,
        "Sonda alterna",
    ]
    with pytest.raises(UnsafePath, match="ambiguos"):
        participants_from({"P1": ["Sonda"], "P2": ["Sonda: Coral"]})
    with pytest.raises(UnsafePath, match="más de una vez"):
        participants_from({"P1": ["Sonda"], "P2": ["Sonda"]})


def test_reports_incomplete_streams_without_echoing_content(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with pytest.raises(ImportIssue, match="primer encabezado"):
        detect(io.StringIO("Contenido inventado que no debe aparecer"))
    with pytest.raises(ImportIssue, match="ningún encabezado"):
        detect(io.StringIO("\n"))
    with pytest.raises(ImportIssue, match="controles"):
        detect(io.StringIO("Texto\x00"))
    text = source([("23/5/25", "09:00", f"{ACTOR}: primera\nsegunda")])
    detected = detect(text)
    text.seek(0)
    monkeypatch.setattr("wapptune.ingestion.parser.MAX_MESSAGE", 8)
    with pytest.raises(ImportIssue, match="límite"):
        list(parse(text, detected, {ACTOR: "P1", OTHER: "P2"}))
