# Controles para el código público

La separación física es la protección principal. Los hooks son una segunda
barrera: revisan rutas exactas, modos y tamaños Git, UTF-8, indicadores de
datos personales, chats, punteros de pesos y secretos mediante Gitleaks. `check`
evalúa el working tree y el índice; `audit` añade las revisiones alcanzables.
El hook pre-push valida cada punta real y todos sus ancestros; en fase 0 solo
se admiten pushes de ramas. La auditoría rechaza clones superficiales.
Al revisar mensajes de commits, solo la línea exacta de firma pública de
Dependabot se exceptúa de los patrones. El resto del mensaje se audita.

La auditoría no muestra rutas potencialmente privadas, coincidencias ni
fingerprints. Para rutas prohibidas o ignoradas no abre el contenido. En código
con ruta autorizada inspecciona los bytes localmente: ninguna regla identifica
todas las conversaciones posibles. El límite general es 96 KiB, con una excepción
de 2 MiB para `uv.lock`. Los productos normales de herramientas, como `.venv`,
se excluyen y no son un lugar autorizado para datos privados.

## Aislamiento de agentes

Usa una cuenta de desarrollo sin permisos sobre el espacio privado y una cuenta
local separada para ejecuciones privadas. La cuenta del agente no debe compartir
grupo, volúmenes, sockets de administración ni acceso privilegiado con la otra.
En contenedores, monta solo lo indispensable, sin socket de Docker. Para
ejecución privada sin interfaz, usa un espacio de nombres de red sin interfaces
externas o un contenedor con `--network none`. Configura cachés y temporales
dentro del espacio privado, y verifica permisos `700`/`600` y `umask 077`.
El benchmark sintético usa Bubblewrap; las variables offline complementan el
aislamiento del sistema.

En [OpenCode V2](https://opencode.ai/docs/permissions/), instala estas reglas
en la configuración del entorno de desarrollo; no añadas rutas personales al
proyecto. Limita por separado qué MCP, conectores o plugins cargará ese entorno.
Las reglas son una capa adicional; un intérprete de comandos hereda los permisos
reales de su cuenta y la configuración puede ser sobrescrita por otra de mayor
precedencia.

```jsonc
{
  "$schema": "https://opencode.ai/config.json",
  "snapshots": false,
  "permissions": [
    { "action": "external_directory", "resource": "*", "effect": "deny" },
    { "action": "read", "resource": "*", "effect": "ask" },
    { "action": "edit", "resource": "*", "effect": "ask" },
    { "action": "shell", "resource": "*", "effect": "ask" },
    { "action": "shell", "resource": "git push *", "effect": "deny" },
    { "action": "shell", "resource": "gh repo edit *", "effect": "deny" },
    { "action": "webfetch", "resource": "*", "effect": "ask" },
    { "action": "websearch", "resource": "*", "effect": "ask" }
  ]
}
```

Ejecuta operaciones privadas sin OpenCode ni un proveedor remoto. Para una
futura interfaz, limita la escucha a `127.0.0.1`, controla el acceso local y no
habilites túneles. Los permisos del agente no bloquean el egreso de la aplicación.

## GitHub

La cuenta que aloja un repositorio público es visible aunque no haya ningún dato
de participantes. Trabaja primero en privado y revisa todas las ramas,
etiquetas y archivos remotos disponibles. La revisión de dependencias del PR
se ejecuta al ser público; la auditoría desde el lockfile funciona en ambos casos.
La protección de ramas, alertas y protección de envío dependen del plan y se
deben verificar en el repositorio. La CI tiene permisos de lectura y no publica
salidas de pruebas ni usa GPU.
