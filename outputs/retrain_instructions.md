# Retreino LoRA após correções P0

Execute **dentro do container Docker** com GPU:

```bash
source /opt/ros/jazzy/setup.bash
source /root/lara/install/setup.bash
cd /root/lara

# Dataset já regenerado com entidades (72/99 linhas com ≥1 slot)
python3 -m lara_nlp.utils.build_dataset_lara

python3 -m lara_nlp.experiments.treinar_lara \
  --dataset src/lara_nlp/data/dataset_lara.jsonl \
  --output models/lara_lora_v3 \
  --max-steps 120
# Defaults G15: max_seq_length=1536, lora_r=8 (LARA_GPU_MEM_FRACTION=0.45)

# Reavaliar holdout
export LARA_EVAL_DATASET=dataset_validacao.jsonl
export LARA_EVAL_OUTPUT_CSV=resultados_validacao_post_p0.csv
ros2 launch lara_nlp lara_pipeline.launch.py kb_validation:=true
# terminal 2:
ros2 run lara_nlp evaluator_node
```

Compare `resultados_validacao.csv` (baseline) com `resultados_validacao_post_p0.csv`.

Baseline documentado em `outputs/auditoria_lara_2026.md`.
