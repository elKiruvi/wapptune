# WappTune

**Código abierto. Conversaciones privadas.**

WappTune es un proyecto de código abierto para el fine-tuning local de modelos
de lenguaje con conversaciones de WhatsApp, con prioridad en privacidad y
seguridad. Es independiente y no está afiliado, respaldado ni desarrollado
por WhatsApp o Meta.

La base incluye diagnóstico, auditoría y un benchmark de modelos con texto
sintético. La fase 1 incorpora [ingestión privada](docs/ingestion.md) de
exportaciones TXT con consentimiento y aislamiento de red. La importación
prepara registros intermedios; la limpieza y la simulación son fases posteriores.

## Inicio rápido

En Linux x86-64, con Git y UV instalados:

```bash
uv sync --locked
uv run --no-sync wapptune --help
uv run --no-sync wapptune doctor
make check
```

Para contribuir, instala los hooks y ejecuta la auditoría antes de preparar un
commit:

```bash
make hooks
uv run --no-sync wapptune security audit
```

Consulta la [guía de instalación](docs/instalacion.md), el [modelo de
amenazas](docs/modelo_amenazas.md) y el [plan de desarrollo](docs/roadmap.md).
El código de WappTune tiene licencia [MIT](LICENSE); el modelo base tiene su
propia licencia, indicada en [la decisión de modelo](docs/modelo.md).
