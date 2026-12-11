# Contribuir

Usa Linux x86-64, Git y UV. Ejecuta `uv sync --locked --group security` y `make hooks`
tras clonar. Antes de un cambio, lee el [modelo de amenazas](docs/modelo_amenazas.md).
Los casos de prueba se redactan desde cero; un cambio de política Git debe tener
pruebas y revisión de las rutas concretas que agrega.

```bash
make check docs audit
make audit-deps
```

Prepara solo archivos autorizados; no uses staging masivo. Revisa el índice y
emplea Conventional Commits con la descripción en español. No compartas
información personal para explicar un error. Los cambios de dependencias
requieren revisión humana y las actualizaciones de acciones conservan un SHA.
