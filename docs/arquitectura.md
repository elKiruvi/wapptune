# Límites de almacenamiento y ejecución

| Entorno | Qué contiene | Acceso a red |
|---|---|---|
| Repositorio y CI | Código, configuración genérica y pruebas sintéticas | Dependencias, análisis y operaciones Git autorizadas |
| Caché de preparación | Modelo público fijado; diagnósticos y resultados sintéticos locales, si se guardan | Descarga separada; benchmark con red aislada |
| Espacio privado futuro | Originales, seudónimos, consentimiento, métricas, modelos y demás derivados | Sin tráfico saliente ni agente remoto |

La CLI usa la biblioteca estándar en el núcleo. `security/` valida rutas y
publicación; `training/` prepara y prueba el modelo sin recibir texto externo.
Los grupos UV de desarrollo, entrenamiento y seguridad se instalan por separado.
Evaluación e interfaz tendrán grupos propios cuando haya módulos que los usen.
En fase 0 se usa un bucle de PyTorch con PEFT para inspeccionar la máscara, los
gradientes y las actualizaciones; TRL y Datasets se evalúan cuando exista un
pipeline de entrenamiento completo. Docker no es necesario para el benchmark.

La estructura `src/`, el lockfile, la automatización y la documentación se
inspiran en [Data Science Project Template](https://github.com/JoseRZapata/data-science-project-template).
La implementación es propia. Se evita almacenar un árbol `data/` en el
repositorio y se prescinde de servicios externos de métricas y despliegue.
