#!/usr/bin/env python3
"""Treino supervisionado (SFT) do interpretador LARA com Unsloth e TRL.

Lê ``dataset_lara.jsonl`` (colunas ``instruction`` e ``output_yasmin``),
monta cada exemplo com :func:`lara_nlp.prompt.build_prompt` — o **mesmo**
formato usado na inferência — e executa ``SFTTrainer`` com LoRA 4-bit.

Calibrado para o Dell G15 do robô BILL (RTX 3050 6 GB partilhada com
navegação/visão/manipulação/TTS/STT): LoRA ``r=8``, ``max_seq_length``
via :mod:`lara_nlp.hardware_profile`, ``dataset_num_proc=1``.

Ao contrário da versão anterior, este módulo **não** dispara o treino no
``import``: o ponto de entrada é :func:`main`, protegido por
``if __name__ == "__main__"``. A coluna ``output_bt`` deixou de ser
exigida; o alvo do SFT é o JSON estrito de :mod:`lara_nlp.schema`.

Uso::

    python3 -m lara_nlp.experiments.treinar_lara
    python3 -m lara_nlp.experiments.treinar_lara \\
        --dataset src/lara_nlp/data/dataset_lara.jsonl \\
        --output models/lara_lora_v3

Environment:
    LARA_WORKSPACE: Raiz do workspace (default ``/root/lara``).
    LARA_MAX_SEQ_LENGTH / LARA_LORA_R / LARA_BASE_MODEL:
        ver :mod:`lara_nlp.hardware_profile`.
    O teto ``LARA_GPU_MEM_FRACTION`` do compose (inferência) **não** é
    herdado: o default de ``--gpu-fraction`` é ``0.0`` (sem teto).

Requires:
    GPU NVIDIA com CUDA; VRAM compatível com ``load_in_4bit`` e batch 1
    (perfil G15: RTX 3050 6 GB). O dataset deve existir — gere-o antes com
    ``python3 -m lara_nlp.utils.build_dataset_lara``.
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, Optional, Sequence

from lara_nlp.hardware_profile import (
    BASE_MODEL,
    LORA_R,
    MAX_SEQ_LENGTH,
    apply_hardware_limits,
)


def _workspace() -> Path:
    """Raiz do workspace: env ``LARA_WORKSPACE`` ou ``/root/lara``."""
    return Path(os.environ.get("LARA_WORKSPACE", "/root/lara"))


def _parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    """Interpreta argumentos de linha de comando do treino."""
    workspace = _workspace()
    parser = argparse.ArgumentParser(
        description="SFT LoRA do interpretador LARA (Unsloth + TRL, perfil G15).",
    )
    parser.add_argument(
        "--dataset",
        type=Path,
        default=workspace / "src" / "lara_nlp" / "data" / "dataset_lara.jsonl",
        help="JSONL com instruction + output_yasmin.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("model_v1_overfitted"),
        help="Diretório onde o adaptador LoRA será gravado.",
    )
    parser.add_argument(
        "--base-model",
        default=BASE_MODEL,
        help="Checkpoint HuggingFace de partida (default Phi-3.5-mini).",
    )
    parser.add_argument(
        "--max-steps",
        type=int,
        default=60,
        help="Passos de treino (default 60, teste de overfitting).",
    )
    parser.add_argument(
        "--max-seq-length",
        type=int,
        default=MAX_SEQ_LENGTH,
        help=f"Comprimento máximo de sequência (default {MAX_SEQ_LENGTH}, perfil G15).",
    )
    parser.add_argument(
        "--lora-r",
        type=int,
        default=LORA_R,
        help=f"Rank LoRA (default {LORA_R}; alpha = 2*r). Perfil G15 6 GB VRAM.",
    )
    parser.add_argument(
        "--gpu-fraction",
        type=float,
        default=0.0,
        help=(
            "Fração máxima de VRAM (0.0 = sem teto, default do treino isolado). "
            "Use ex. 0.55 se treinar com visão/STT ativos."
        ),
    )
    parser.add_argument(
        "--cpu-threads",
        type=int,
        default=6,
        help="Threads de CPU para o processo de treino (default 6).",
    )
    return parser.parse_args(argv)


def _format_batch(examples: Dict[str, Any]) -> Dict[str, Any]:
    """Monta o campo ``text`` para o ``SFTTrainer``.

    Args:
        examples: Batch HuggingFace com listas ``instruction`` e
            ``output_yasmin`` de mesmo comprimento.

    Returns:
        Dicionário com chave ``text`` listando um prompt completo por exemplo.

    Raises:
        KeyError: Se o JSONL não tiver a coluna ``output_yasmin``.
    """
    from lara_nlp.prompt import build_prompt, set_world_context
    from lara_nlp.robocup_competition_context import (
        build_competition_context,
        build_llm_world_context_text,
    )

    workspace = _workspace()
    data_dir = workspace / "src" / "lara_nlp" / "data"
    try:
        ctx = build_competition_context(
            names_file=str(data_dir / "names" / "names.md"),
            rooms_file=str(data_dir / "maps" / "room_names.md"),
            locations_file=str(data_dir / "maps" / "location_names.md"),
            objects_file=str(data_dir / "objects" / "objects.md"),
        )
        set_world_context(build_llm_world_context_text(ctx))
    except Exception as exc:
        print(f"Aviso: contexto GPSR não carregado: {exc}", file=sys.stderr)

    if "output_yasmin" not in examples:
        raise KeyError(
            "O dataset precisa da coluna 'output_yasmin' (JSON estrito). "
            "Gere-o com: python3 -m lara_nlp.utils.build_dataset_lara"
        )
    if "output_bt" in examples and "instruction" not in examples:
        raise KeyError(
            "Coluna 'instruction' ausente; 'output_bt' já não é usada."
        )
    texts = [
        build_prompt(instruction, yasmin)
        for instruction, yasmin in zip(
            examples["instruction"], examples["output_yasmin"]
        )
    ]
    return {"text": texts}


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Carrega o dataset, treina o LoRA e grava o adaptador.

    Returns:
        ``0`` em sucesso, ``2`` se o dataset não existir, ``3`` em OOM GPU.
    """
    args = _parse_args(argv)
    dataset_path = args.dataset.resolve()
    if not dataset_path.is_file():
        print(
            f"Erro: dataset não encontrado: {dataset_path}\n"
            "Gere-o com:\n"
            "  python3 -m lara_nlp.utils.build_dataset_lara",
            file=sys.stderr,
        )
        return 2

    # Treino isolado: por defeito sem teto de VRAM (gpu_fraction=0),
    # independentemente de LARA_GPU_MEM_FRACTION=0.32 no compose (inferência).
    apply_hardware_limits(
        gpu_fraction=args.gpu_fraction,
        cpu_threads=args.cpu_threads,
    )

    # Unsloth deve ser importado ANTES de trl/transformers/peft.
    import unsloth  # noqa: F401
    from unsloth import FastLanguageModel

    import torch
    from datasets import load_dataset
    from trl import SFTConfig, SFTTrainer

    torch.cuda.empty_cache()

    max_seq_length = args.max_seq_length
    lora_r = args.lora_r
    lora_alpha = 2 * lora_r

    model, tokenizer = FastLanguageModel.from_pretrained(
        model_name=args.base_model,
        max_seq_length=max_seq_length,
        dtype=None,
        load_in_4bit=True,
    )
    model = FastLanguageModel.get_peft_model(
        model,
        r=lora_r,
        target_modules=[
            "q_proj", "k_proj", "v_proj", "o_proj",
            "gate_proj", "up_proj", "down_proj",
        ],
        lora_alpha=lora_alpha,
        lora_dropout=0,
        bias="none",
        use_gradient_checkpointing="unsloth",
        random_state=3407,
    )

    dataset = load_dataset("json", data_files=str(dataset_path), split="train")
    dataset = dataset.map(_format_batch, batched=True)

    # TRL >= 0.24: dataset_text_field / max_seq_length / packing vão no
    # SFTConfig (não mais como kwargs do SFTTrainer).
    sft_args = SFTConfig(
        per_device_train_batch_size=1,
        gradient_accumulation_steps=8,
        warmup_steps=5,
        max_steps=args.max_steps,
        learning_rate=2e-4,
        fp16=not torch.cuda.is_bf16_supported(),
        bf16=torch.cuda.is_bf16_supported(),
        logging_steps=1,
        optim="adamw_8bit",
        weight_decay=0.01,
        lr_scheduler_type="linear",
        seed=3407,
        output_dir=str(args.output / "trainer_state"),
        dataset_text_field="text",
        max_seq_length=max_seq_length,
        # 1 processo: evita competir pela CPU do i5 com outros nós ROS.
        dataset_num_proc=1,
        packing=False,
    )
    trainer = SFTTrainer(
        model=model,
        processing_class=tokenizer,
        train_dataset=dataset,
        args=sft_args,
    )

    print("\n" + "=" * 40)
    print(" Treinando (perfil G15 / RTX 3050 6 GB)...")
    print(f" max_seq_length={max_seq_length}, lora_r={lora_r}, "
          f"lora_alpha={lora_alpha}, gpu_fraction={args.gpu_fraction}, "
          f"cpu_threads={args.cpu_threads}")
    if torch.cuda.is_available():
        print(f" GPU: {torch.cuda.get_device_name(0)}")
    print("=" * 40)

    inicio = time.time()
    try:
        stats = trainer.train()
    except torch.cuda.OutOfMemoryError:
        torch.cuda.empty_cache()
        print(
            "\nErro: OOM na GPU durante o treino.\n"
            "Sugestões (perfil G15 / 6 GB VRAM partilhada):\n"
            "  - reduzir --max-seq-length (ex.: 1024)\n"
            "  - reduzir --lora-r (ex.: 4)\n"
            "  - libertar VRAM de visão/STT e voltar a tentar\n"
            "  - se treinar com outros nós activos: "
            "--gpu-fraction 0.55",
            file=sys.stderr,
        )
        return 3
    decorrido = time.time() - inicio

    output_dir = args.output
    output_dir.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(str(output_dir))
    tokenizer.save_pretrained(str(output_dir))

    print("\nTREINAMENTO CONCLUÍDO COM SUCESSO!")
    print(f"Tempo total na GPU: {decorrido:.2f} s ({decorrido / 60:.2f} min)")
    print(f"Loss final: {stats.training_loss:.4f}")
    print(f"Adaptador gravado em: {output_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
