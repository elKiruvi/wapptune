# Modelo público para la fase inicial

Se seleccionó [Qwen2.5-1.5B-Instruct](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct)
en la revisión `989aa7980e4cf806f80c7fef2b1adb7bc71aa306`. Tiene 1.543.714.304
parámetros, licencia Apache-2.0 y acceso sin autenticación. Los seis archivos
aprobados suman 3.094.518.339 bytes; solo se descargan los pesos safetensors,
el tokenizer, los archivos de configuración necesarios y la licencia.
El manifiesto revisado está en `src/wapptune/training/model.toml`.

Este checkpoint instruct tiene plantilla conversacional oficial, español
declarado y una arquitectura causal de texto bien soportada. Preferimos
instruct para partir de una capacidad de conversación verificable con poco
ajuste. Un checkpoint base de la misma familia sería una comparación útil
posterior, pero no tiene el mismo comportamiento de chat de partida.

## Matriz de decisión

Puntuación técnica orientativa de 1 (desfavorable) a 5 (favorable):
**V**iabilidad de entrenamiento 30%, **E**spañol conversacional 25%,
**M**emoria 15%, compatibilidad con **A**daptadores 10%, **L**icencia y seguridad
10%, **T**okenización 5%, madurez del ec**O**sistema 5%. La puntuación no es
un benchmark: salvo el candidato elegido, se usaron fichas oficiales,
metadatos de los pesos y estimaciones para una GPU de VRAM limitada.
El español se valoró por soporte declarado y orientación conversacional,
no comparando cifras publicadas en protocolos distintos. La tokenización de
alternativas queda sin prueba empírica.

| Modelo oficial | Parámetros en pesos; descarga de pesos | Licencia / acceso | V/E/M/A/L/T/O | Puntos |
|---|---|---|---|---:|
| [Qwen2.5-1.5B-Instruct](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct) | 1,54 B; 3,09 GB | Apache-2.0, abierto | 5/4/4/5/5/4/5 | **4,55** |
| [Qwen3.5-0.8B](https://huggingface.co/Qwen/Qwen3.5-0.8B) | 0,87 B; 1,75 GB | Apache-2.0, abierto | 4/3/5/3/5/3/3 | 3,80 |
| [Qwen3.5-2B](https://huggingface.co/Qwen/Qwen3.5-2B) | 2,27 B; 4,55 GB | Apache-2.0, abierto | 3/4/4/3/5/3/3 | 3,60 |
| [Qwen3-1.7B](https://huggingface.co/Qwen/Qwen3-1.7B) | 2,03 B en archivos; 4,06 GB | Apache-2.0, abierto | 4/4/3/5/5/3/5 | 4,05 |
| [Gemma 3 1B IT](https://huggingface.co/google/gemma-3-1b-it) | 1,00 B; 2,00 GB | Gemma, con aceptación | 2/4/4/4/2/3/4 | 3,15 |
| [Gemma 4 E2B IT](https://huggingface.co/google/gemma-4-E2B-it) | 5,12 B en archivos; 10,25 GB | Apache-2.0, abierto | 1/4/1/3/5/3/3 | 2,55 |
| [Llama 3.2 1B Instruct](https://huggingface.co/meta-llama/Llama-3.2-1B-Instruct) | 1,24 B; 2,47 GB | Llama 3.2 Community, con aceptación | 2/4/4/4/2/3/5 | 3,20 |
| [SmolLM3-3B](https://huggingface.co/HuggingFaceTB/SmolLM3-3B) | 3,08 B; 6,15 GB | Apache-2.0, abierto | 2/4/2/4/5/3/4 | 3,15 |
| [Phi-4-mini-instruct](https://huggingface.co/microsoft/Phi-4-mini-instruct) | 3,84 B; 7,67 GB | MIT, abierto | 1/4/2/4/5/3/4 | 2,85 |
| [Ministral-3-3B-Instruct](https://huggingface.co/mistralai/Ministral-3-3B-Instruct-2512) | 3,85 B; 4,67 GB en su formato | Apache-2.0, abierto | 2/4/2/3/5/3/3 | 3,00 |
| [LFM2-1.2B](https://huggingface.co/LiquidAI/LFM2-1.2B) | 1,17 B; 2,34 GB | Licencia propia, abierto | 4/3/4/3/2/3/3 | 3,35 |

Los recuentos corresponden al metadato safetensors del Hub, que puede
contar pesos duplicados como tensores almacenados o distinguirse del marketing
de parámetros activos. El tamaño no incluye archivos auxiliares. Qwen3
instruct en modo sin razonamiento es una alternativa de texto. Qwen3.5-0.8B
reduce memoria, aunque su arquitectura multimodal exige validar otra ruta de
carga. Se evitó descargar modelos alternativos. La viabilidad de PEFT se
demostró solo para el modelo seleccionado; no se ejecutaron TRL ni kernels
del Hub.

## Parámetros y límites

Se usan FP16, rango LoRA 8, `alpha=16`, dropout 0,05, AdamW con `1e-4`,
batch 1, semilla 42, dos pasos, gradientes con checkpointing y un límite de
512 tokens sin truncar el objetivo. QLoRA usa doble cuantización NF4 y
cálculo FP16. El prefijo de conversación se comprueba token a token y se
excluye de la pérdida. El adaptador se vuelve a cargar y se comparan sus
tensores. Esta prueba comprueba compatibilidad, no calidad ni capacidad de
generalización.

El contexto anunciado por el editor es un límite del modelo, no un presupuesto
viable de entrenamiento. La memoria de entrenamiento incluye activaciones,
logits, CUDA y optimizador, además de los pesos. Como referencia teórica,
los pesos FP16 de un modelo de 3 B ya rondan 5,6 GiB sin activaciones.
Con 4 bits la memoria de pesos lineales baja, pero no la de todas las capas,
activaciones o buffers. Para intentar un tamaño superior se debe medir con
batch 1, contexto corto y margen; si falta memoria, acorta el contexto,
habilita checkpointing, usa QLoRA o elige un candidato menor. QLoRA tiene
prioridad si ofrece margen en las mediciones locales; LoRA es la alternativa
sin dependencia del backend cuantizado. Los resultados por equipo quedan
fuera de Git.
