# Canvas LARA

Pasta padrão para artefatos **Cursor Canvas** (`.canvas.tsx`) do LARA.
Estes ficheiros são versionados no git; o preview ao vivo do Cursor só
funciona via symlink na pasta gerenciada pelo IDE.

## Convenção

| Regra | Detalhe |
| ----- | ------- |
| Nome | kebab-case + sufixo `.canvas.tsx` (ex.: `resultados-testes-lara.canvas.tsx`) |
| Conteúdo | Um ficheiro por canvas; só imports de `cursor/canvas`; dados **embutidos** (sem `fetch`) |
| Fonte de dados | `outputs/metrics/metrics_data.json` (gerado pelo `metrics_collector` / `metrics_report`) |

## Preview no Cursor

O IDE só deteta canvases em:

```text
~/.cursor/projects/<workspace>/canvases/*.canvas.tsx
```

Após clonar o repo ou adicionar um canvas novo, no **host**:

```bash
./bill_ws/src/lara/scripts/sync_canvas_symlinks.sh
```

Isso cria symlinks `canvases/<nome>.canvas.tsx` → `bill_ws/src/lara/canvas/<nome>.canvas.tsx`.

Abra o ficheiro (via link no chat ou Quick Open) e use o preview Canvas ao lado do chat.

## Fluxo após novos testes

1. No container, com pipeline + métricas:

   ```bash
   ros2 launch bill_bringup lara.launch.py pipeline_trace:=1 kb_validation:=true metrics:=1
   # outro terminal:
   ros2 run lara_nlp validation_runner
   ```

2. Confirme saídas em `outputs/metrics/` (`metrics_runs.jsonl`, `metrics_report.md`, `metrics_data.json`).

3. Regenerar só o relatório (opcional):

   ```bash
   ros2 run lara_nlp metrics_report
   ```

4. Atualize o bloco `DATA` no `.canvas.tsx` correspondente a partir de `metrics_data.json`.

5. Se o symlink ainda não existir: `./scripts/sync_canvas_symlinks.sh`.

## Ficheiros

| Ficheiro | Descrição |
| -------- | --------- |
| `resultados-testes-lara.canvas.tsx` | Métricas por execução (latência, intents, KB, BT↔MC, GPU) |
