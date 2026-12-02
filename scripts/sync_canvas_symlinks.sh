#!/usr/bin/env bash
# Cria/atualiza symlinks dos Canvas LARA no diretório gerenciado pelo Cursor.
# Fonte canônica: bill_ws/src/lara/canvas/*.canvas.tsx (versionado no git).
# Preview do IDE só detecta arquivos em ~/.cursor/projects/<workspace>/canvases/.
#
# Uso (no host, a partir de qualquer cwd):
#   ./bill_ws/src/lara/scripts/sync_canvas_symlinks.sh
#   # ou:
#   bash /caminho/para/billeagle/bill_ws/src/lara/scripts/sync_canvas_symlinks.sh

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LARA_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
CANVAS_SRC="${LARA_ROOT}/canvas"

# Detecta o diretório canvases do Cursor a partir do workspace billeagle.
REPO_ROOT="$(cd "${LARA_ROOT}/../../.." && pwd)"
CURSOR_PROJECTS="${HOME}/.cursor/projects"
# Nome padrão do projeto Cursor para este workspace (home-bill8-billeagle).
DEFAULT_DST="${CURSOR_PROJECTS}/home-bill8-billeagle/canvases"

if [[ -n "${CURSOR_CANVASES_DIR:-}" ]]; then
  CANVAS_DST="${CURSOR_CANVASES_DIR}"
elif [[ -d "${DEFAULT_DST}" ]]; then
  CANVAS_DST="${DEFAULT_DST}"
else
  # Fallback: procura canvases/ sob projects cujo caminho bate com o repo.
  CANVAS_DST=""
  if [[ -d "${CURSOR_PROJECTS}" ]]; then
    for d in "${CURSOR_PROJECTS}"/*/canvases; do
      [[ -d "$d" ]] || continue
      CANVAS_DST="$d"
      break
    done
  fi
fi

if [[ -z "${CANVAS_DST}" ]]; then
  echo "Erro: não encontrei ~/.cursor/projects/.../canvases."
  echo "Defina CURSOR_CANVASES_DIR ou abra o projeto no Cursor uma vez."
  exit 1
fi

if [[ ! -d "${CANVAS_SRC}" ]]; then
  echo "Erro: pasta fonte inexistente: ${CANVAS_SRC}"
  exit 1
fi

mkdir -p "${CANVAS_DST}"

shopt -s nullglob
files=("${CANVAS_SRC}"/*.canvas.tsx)
if [[ ${#files[@]} -eq 0 ]]; then
  echo "Nenhum *.canvas.tsx em ${CANVAS_SRC}"
  exit 0
fi

echo "Fonte:  ${CANVAS_SRC}"
echo "Destino: ${CANVAS_DST}"
echo "Repo:   ${REPO_ROOT}"

for src in "${files[@]}"; do
  base="$(basename "${src}")"
  dst="${CANVAS_DST}/${base}"
  # Remove arquivo regular ou symlink antigo para evitar duplicata.
  if [[ -e "${dst}" || -L "${dst}" ]]; then
    rm -f "${dst}"
  fi
  ln -s "${src}" "${dst}"
  echo "  link ${base} -> ${src}"
done

echo "OK: ${#files[@]} symlink(s) atualizado(s)."
