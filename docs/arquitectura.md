# Límites de almacenamiento y ejecución

| Entorno | Qué contiene | Acceso a red |
|---|---|---|
| Repositorio y CI | Código, configuración genérica y pruebas sintéticas | Dependencias, análisis y operaciones Git autorizadas |
| Caché de preparación | Modelo público fijado; diagnósticos y resultados sintéticos locales, si se guardan | Descarga separada; benchmark con red aislada |
| Espacio privado | Originales, consentimiento, asignación P1/P2, resultados e informes; en el futuro, modelos y demás derivados | Sin tráfico saliente ni agente remoto |

La CLI usa la biblioteca estándar en el núcleo. `security/` valida rutas y
publicación; `training/` prepara y prueba el modelo sin recibir texto externo.
Los grupos UV de desarrollo, entrenamiento y seguridad se instalan por separado.
Evaluación e interfaz tendrán grupos propios cuando haya módulos que los usen.
En fase 0 se usa un bucle de PyTorch con PEFT para inspeccionar la máscara, los
gradientes y las actualizaciones; TRL y Datasets se evalúan cuando exista un
pipeline de entrenamiento completo. Docker no es necesario para el benchmark.

`ingestion/formats.py` detecta el formato sobre una copia temporal estable.
`parser.py` produce registros en orden original; `importer.py` escribe JSONL
incremental y confirma cada lote con un manifiesto. `security/private.py`,
`consent.py` y `sandbox.py` separan el almacenamiento, la autorización y el
proceso aislado; la CLI muestra únicamente diagnósticos y contadores.

La estructura `src/`, el lockfile, la automatización y la documentación se
inspiran en [Data Science Project Template](https://github.com/JoseRZapata/data-science-project-template).
La implementación es propia. Se evita almacenar un árbol `data/` en el
repositorio y se prescinde de servicios externos de métricas y despliegue.
