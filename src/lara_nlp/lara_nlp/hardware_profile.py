#!/usr/bin/env python3
"""Perfil de hardware do robô BILL (Dell G15) e limites de recursos do LARA.

O LARA partilha GPU, CPU e RAM com os demais consumidores reais do bill_ws:

- Whisper (STT)
- Ultralytics YOLO + dlib (visão)
- Piper (TTS)
- Ollama qwen2.5:0.5b (QA contextual)
- Nav2 / manipulação / câmera

Defaults calibrados para operação **embarcada** no G15 (bill_ws completo):

- GPU: NVIDIA RTX 3050 Laptop (~4 GB VRAM visíveis ao CUDA; não 6 GB)
- CPU: Intel i5 12ª geração (~12 threads lógicas)
- RAM: 16 GB DDR4
- Modelo: Phi-3.5-mini-instruct (3.8B), 4-bit + LoRA

Overrides via variáveis de ambiente:

    LARA_MAX_SEQ_LENGTH   (default 1024 — KV-cache cabe na 3050 4 GB)
    LARA_GPU_MEM_FRACTION (default 0.90 ≈ teto alto; 0 = sem teto)
    LARA_CPU_THREADS      (default 3)
    LARA_LORA_R           (default 8)

Para treino/avaliação isolada (sem Whisper/visão/Ollama), o script de
treino passa ``gpu_fraction=0`` (sem teto) por defeito. Para partilhar a
GPU com outros nós durante o treino::

    python3 -m lara_nlp.experiments.treinar_lara --gpu-fraction 0.55
"""
from __future__ import annotations

import logging
import os
from typing import Optional

logger = logging.getLogger(__name__)

#: Comprimento máximo de sequência (prompt + geração). 1024 encolhe o
#: KV-cache o suficiente para Phi-3.5 4-bit + generate na 3050 ~4 GB.
MAX_SEQ_LENGTH: int = int(os.environ.get("LARA_MAX_SEQ_LENGTH", "1024"))

#: Fração máxima da VRAM que o processo LARA pode consumir.
#: Default 0.90: na 3050 Laptop (~3.7 GB) o modelo 4-bit já ocupa ~3 GB;
#: 0.32 impedia até o load. Baixe (ex. 0.55) só se partilhar com YOLO/STT
#: e couber. Valor ``<= 0`` = sem teto (treino/inferência isolada).
GPU_MEM_FRACTION: float = float(os.environ.get("LARA_GPU_MEM_FRACTION", "0.90"))

#: Threads de CPU reservadas ao processo LARA (das ~12 do i5).
#: 3 deixa margem para Nav2, câmera e Whisper em paralelo.
CPU_THREADS: int = int(os.environ.get("LARA_CPU_THREADS", "3"))

#: Rank LoRA default (r=8 em vez de 16) para reduzir footprint de
#: ativações/otimizador na RTX 3050 6 GB.
LORA_R: int = int(os.environ.get("LARA_LORA_R", "8"))

#: Checkpoint HuggingFace de partida (Phi-3.5-mini, 3.8B).
BASE_MODEL: str = os.environ.get(
    "LARA_BASE_MODEL", "unsloth/Phi-3.5-mini-instruct"
)


def apply_hardware_limits(
    *,
    gpu_fraction: Optional[float] = None,
    cpu_threads: Optional[int] = None,
) -> None:
    """Aplica os tetos de VRAM e CPU do perfil G15 ao processo atual.

    Deve ser chamada **antes** de carregar o modelo. É idempotente o
    suficiente para ser chamada em inferência e em treino.

    Args:
        gpu_fraction: Override pontual da fração de VRAM (senão usa
            :data:`GPU_MEM_FRACTION`). Valor ``<= 0`` desativa o teto
            (não chama ``set_per_process_memory_fraction``), deixando o
            alocador CUDA usar a VRAM disponível — padrão do treino
            isolado.
        cpu_threads: Override pontual do nº de threads (senão usa
            :data:`CPU_THREADS`).
    """
    frac = GPU_MEM_FRACTION if gpu_fraction is None else gpu_fraction
    threads = CPU_THREADS if cpu_threads is None else cpu_threads

    # Limitar threads de BLAS/OpenMP *antes* de importar torch em alguns
    # caminhos; se torch já estiver carregado, set_num_threads ainda aplica.
    os.environ.setdefault("OMP_NUM_THREADS", str(threads))
    os.environ.setdefault("MKL_NUM_THREADS", str(threads))

    try:
        import torch
    except ImportError:
        logger.warning(
            "LARA hardware: torch indisponível; limites de GPU/CPU não aplicados."
        )
        return

    torch.set_num_threads(threads)

    if torch.cuda.is_available():
        device_name = torch.cuda.get_device_name(0)
        total_gb = torch.cuda.get_device_properties(0).total_memory / (1024**3)
        if frac <= 0:
            logger.info(
                "LARA hardware: GPU=%s (%.1f GB), fraction=uncapped, "
                "max_seq=%d, cpu_threads=%d, lora_r=%d",
                device_name,
                total_gb,
                MAX_SEQ_LENGTH,
                threads,
                LORA_R,
            )
            return
        try:
            torch.cuda.set_per_process_memory_fraction(frac)
            logger.info(
                "LARA hardware: GPU=%s (%.1f GB), fraction=%.2f (~%.1f GB), "
                "max_seq=%d, cpu_threads=%d, lora_r=%d",
                device_name,
                total_gb,
                frac,
                total_gb * frac,
                MAX_SEQ_LENGTH,
                threads,
                LORA_R,
            )
        except Exception as exc:  # noqa: BLE001 — best-effort no startup
            logger.warning(
                "LARA hardware: falha ao aplicar GPU mem fraction: %s", exc
            )
    else:
        logger.info(
            "LARA hardware: CUDA indisponível; cpu_threads=%d, max_seq=%d",
            threads,
            MAX_SEQ_LENGTH,
        )
