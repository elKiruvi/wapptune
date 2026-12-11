# Instalar y comprobar WappTune

Requisitos de fase 0: Linux x86-64, Git, UV de la serie 0.12 compatible con
`pyproject.toml` y Python 3.12 gestionado por UV. Para la preparación pública
y el benchmark aislado también necesitas Bubblewrap (`bwrap`); el
entrenamiento sintético requiere una GPU NVIDIA y un controlador funcional.

## Núcleo y seguridad

```bash
uv sync --locked --no-dev
uv run --no-sync wapptune --version
uv run --no-sync wapptune doctor
```

Para contribuir, instala los grupos de desarrollo y seguridad:

```bash
uv sync --locked --group security
make hooks
make check docs audit
make audit-deps
```

`make hooks` instala Gitleaks desde la versión oficial fijada y verificada por
SHA-256. `make audit-deps` consulta el catálogo público de vulnerabilidades sobre
las versiones de todos los grupos ya fijadas en el lockfile. Se consulta PyTorch
por su versión base; la variante CUDA no tiene versión separada en PyPI. El
lockfile conserva el artefacto CUDA y sus hashes.

## Descarga y benchmark sintético

Desde una cuenta o un contenedor de desarrollo sin datos privados:

```bash
uv sync --locked --group training
mkdir -p -m 700 "$HOME/.cache"
uv run --no-sync wapptune model inspect
sh scripts/model-sandbox.sh download
sh scripts/model-sandbox.sh benchmark lora
sh scripts/model-sandbox.sh benchmark qlora
```

El comando de descarga requiere Internet. El benchmark monta la caché pública
en solo lectura, crea un espacio de red independiente y usa un temporal en
memoria. Los comandos de hardware y benchmark muestran resultados locales;
no los redirijas al repositorio. La caché requiere un directorio propio con
permisos `700` y no debe estar dentro de Git. El sandbox espera la primera GPU
NVIDIA y no instala controladores ni componentes del sistema.
