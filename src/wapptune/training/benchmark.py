"""Inferencia y dos pasos de entrenamiento sobre frases sintéticas fijas."""

import resource
import tempfile
from pathlib import Path
from time import perf_counter
from typing import Any

from wapptune.training.base_model import ModelBlocked, local_snapshot, require_offline

SEED = 42
CONTEXT_LIMIT = 512
MAX_NEW_TOKENS = 32
STEPS = 2
SYSTEM_MESSAGE = "Responde en español con naturalidad y en una frase breve."
USER_MESSAGE = "¿Qué le dirías a un amigo que propone merendar chocolate con churros? 😊"
TARGET = "¡Me apunto! 😄 Guardame unos churros, que llego en un ratito."
UNICODE_PROBE = "¡Sí! Acompáñame mañana 👩🏽‍💻 🍫 ☕"


def answer_labels(prefix: list[int], full: list[int], limit: int, eos: int) -> list[int]:
    """Enmascara el contexto y rechaza secuencias que truncan la respuesta."""
    if not prefix or len(full) > limit or len(prefix) >= len(full):
        raise ModelBlocked("La secuencia sintética no cabe sin truncar la respuesta.")
    if full[: len(prefix)] != prefix:
        raise ModelBlocked("La plantilla no permite verificar la frontera de la respuesta.")
    try:
        end = full.index(eos, len(prefix))
    except ValueError:
        raise ModelBlocked("La respuesta no contiene el token de cierre esperado.") from None
    if end == len(prefix):
        raise ModelBlocked("La respuesta sintética está vacía.")
    return [-100] * len(prefix) + full[len(prefix) : end + 1] + [-100] * (len(full) - end - 1)


def as_chat_ids(tokenizer: Any, messages: list[dict[str, str]], *, prompt: bool) -> list[int]:
    """Aplica la plantilla oficial sin introducir tokens especiales duplicados."""
    result = tokenizer.apply_chat_template(
        messages, tokenize=True, add_generation_prompt=prompt, return_dict=False
    )
    return list(result)


def training_example(tokenizer: Any) -> tuple[list[int], list[int]]:
    """Usa una ventana larga sintética sin mezclar fuentes ni recortar la respuesta."""
    system = {"role": "system", "content": SYSTEM_MESSAGE}
    synthetic_context = "En el planeta de juguete hay nubes de cacao y tazas de cartón. "
    for copies in range(32, -1, -1):
        user = {"role": "user", "content": synthetic_context * copies + USER_MESSAGE}
        complete = as_chat_ids(
            tokenizer, [system, user, {"role": "assistant", "content": TARGET}], prompt=False
        )
        if len(complete) <= CONTEXT_LIMIT:
            prefix = as_chat_ids(tokenizer, [system, user], prompt=True)
            return complete, answer_labels(prefix, complete, CONTEXT_LIMIT, tokenizer.eos_token_id)
    raise ModelBlocked("No se pudo construir el lote sintético.")


def benchmark(quantized: bool) -> dict[str, object]:
    """Mide el modelo aprobado en CUDA, sin red ni persistencia del adaptador."""
    require_offline()
    snapshot = local_snapshot()
    import torch
    from peft import (
        LoraConfig,
        PeftModel,
        get_peft_model,
        get_peft_model_state_dict,
        prepare_model_for_kbit_training,
    )
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

    if not torch.cuda.is_available():
        raise ModelBlocked("El benchmark requiere una GPU CUDA accesible.")
    torch.manual_seed(SEED)
    free, total = torch.cuda.mem_get_info()
    if free < 4 * 2**30:
        raise ModelBlocked("Se requieren al menos 4 GiB de VRAM libre para iniciar la prueba.")
    torch.cuda.reset_peak_memory_stats()
    options = {"local_files_only": True, "trust_remote_code": False}
    precision = torch.float16
    load_options: dict[str, Any] = {
        **options,
        "dtype": precision,
        "device_map": {"": 0},
        "use_safetensors": True,
        "attn_implementation": "sdpa",
        "use_kernels": False,
    }
    if quantized:
        load_options["quantization_config"] = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_use_double_quant=True,
            bnb_4bit_compute_dtype=precision,
        )

    try:
        tokenizer = AutoTokenizer.from_pretrained(snapshot, **options)
        if tokenizer.decode(tokenizer.encode(UNICODE_PROBE, add_special_tokens=False)) != (
            UNICODE_PROBE
        ):
            raise ModelBlocked("El tokenizer no conservó el español y los emojis de prueba.")
        model = AutoModelForCausalLM.from_pretrained(snapshot, **load_options)
        inference = synthetic_inference(torch, model, tokenizer)
        train_ids, labels = training_example(tokenizer)

        if quantized:
            model = prepare_model_for_kbit_training(model, use_gradient_checkpointing=True)
        else:
            model.gradient_checkpointing_enable(
                gradient_checkpointing_kwargs={"use_reentrant": False}
            )
        tuned = get_peft_model(
            model,
            LoraConfig(
                r=8,
                lora_alpha=16,
                lora_dropout=0.05,
                target_modules=["q_proj", "v_proj"],
                bias="none",
                task_type="CAUSAL_LM",
            ),
        )
        losses = train_and_verify(torch, tuned, train_ids, labels)
        with tempfile.TemporaryDirectory() as temporary:
            tuned.save_pretrained(temporary, safe_serialization=True)
            if not (Path(temporary) / "adapter_model.safetensors").is_file():
                raise ModelBlocked("El adaptador no se guardó como safetensors.")
            before = {
                key: value.detach().cpu().clone()
                for key, value in get_peft_model_state_dict(tuned).items()
            }
            base = tuned.unload()
            reloaded = PeftModel.from_pretrained(base, temporary, local_files_only=True)
            after = get_peft_model_state_dict(reloaded)
            if before.keys() != after.keys() or not all(
                torch.equal(value, after[key].cpu()) for key, value in before.items()
            ):
                raise ModelBlocked("El adaptador recargado difiere del adaptador entrenado.")
    except torch.cuda.OutOfMemoryError:
        raise ModelBlocked("Memoria CUDA insuficiente para el smoke test sintético.") from None
    except (ValueError, RuntimeError) as error:
        if isinstance(error, ModelBlocked):
            raise
        raise ModelBlocked(f"El backend del modelo falló ({type(error).__name__}).") from None

    return {
        **inference,
        "método": "QLoRA NF4" if quantized else "LoRA",
        "cuda": torch.version.cuda,
        "fp16": True,
        "bf16_nativo": bool(torch.cuda.is_bf16_supported(including_emulation=False)),
        "semilla": SEED,
        "tokens_entrenados": len(train_ids),
        "tokens_con_pérdida": sum(label != -100 for label in labels),
        "pérdidas": losses,
        "adaptador_verificado": True,
        "vram_libre_al_inicio_mib": round(free / 2**20, 1),
        "vram_total_mib": round(total / 2**20, 1),
        "vram_pico_asignada_mib": round(torch.cuda.max_memory_allocated() / 2**20, 1),
        "vram_pico_reservada_mib": round(torch.cuda.max_memory_reserved() / 2**20, 1),
        "ram_pico_del_proceso_mib": round(
            resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1
        ),
    }


def synthetic_inference(torch: Any, model: Any, tokenizer: Any) -> dict[str, object]:
    """Cronometra una generación después del calentamiento sin incluir la carga."""
    ids = as_chat_ids(
        tokenizer,
        [
            {"role": "system", "content": SYSTEM_MESSAGE},
            {"role": "user", "content": USER_MESSAGE},
        ],
        prompt=True,
    )
    prompt = torch.tensor([ids], device="cuda")
    mask = torch.ones_like(prompt)
    model.eval()
    with torch.inference_mode():
        model.generate(prompt, attention_mask=mask, do_sample=False, max_new_tokens=2)
        torch.cuda.synchronize()
        start = perf_counter()
        response = model.generate(
            prompt, attention_mask=mask, do_sample=False, max_new_tokens=MAX_NEW_TOKENS
        )
        torch.cuda.synchronize()
        seconds = perf_counter() - start
    tokens = response[0, len(ids) :]
    text = tokenizer.decode(tokens.tolist(), skip_special_tokens=True).strip()
    if not text or "\ufffd" in text:
        raise ModelBlocked("La generación sintética produjo una respuesta vacía o incompleta.")
    return {
        "latencia_generación_s": round(seconds, 3),
        "tokens_generados": len(tokens),
        "tokens_por_segundo": round(len(tokens) / seconds, 2),
        "respuesta_sintética": text,
        "unicode_verificado": True,
        "vram_pico_inferencia_mib": round(torch.cuda.max_memory_allocated() / 2**20, 1),
    }


def train_and_verify(
    torch: Any, model: Any, input_ids: list[int], labels: list[int]
) -> list[float]:
    """Ejecuta forward, backward y optimizer step exclusivamente sobre LoRA."""
    trainable = [(name, param) for name, param in model.named_parameters() if param.requires_grad]
    if not trainable or any("lora_" not in name for name, _ in trainable):
        raise ModelBlocked("Se detectaron parámetros entrenables fuera del adaptador.")
    parameters = [param for _, param in trainable]
    initial = [param.detach().cpu().clone() for param in parameters]
    optimizer = torch.optim.AdamW(parameters, lr=1e-4)
    inputs = torch.tensor([input_ids], device="cuda")
    target = torch.tensor([labels], device="cuda")
    model.train()
    losses: list[float] = []
    for _ in range(STEPS):
        optimizer.zero_grad(set_to_none=True)
        output = model(
            input_ids=inputs, attention_mask=torch.ones_like(inputs), labels=target, use_cache=False
        )
        loss = output.loss
        if not torch.isfinite(loss).item():
            raise ModelBlocked("La pérdida sintética no es finita.")
        loss.backward()
        if any(
            param.grad is None or not torch.isfinite(param.grad).all().item()
            for param in parameters
        ):
            raise ModelBlocked("Un gradiente LoRA falta o no es finito.")
        optimizer.step()
        losses.append(round(loss.item(), 5))
    if not any(
        not torch.equal(param.detach().cpu(), original)
        for param, original in zip(parameters, initial, strict=True)
    ):
        raise ModelBlocked("Los pasos de entrenamiento no actualizaron el adaptador.")
    torch.cuda.synchronize()
    return losses
