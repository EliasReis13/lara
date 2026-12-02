#!/bin/bash
# Overnight supervisor: wait for current run_blocks, then resume incomplete
# blocks until fisica_1000_v3_gazebo reaches 1000/1000. Never zeros done,
# never deletes results.tsv, never kills an existing run_blocks.
set -uo pipefail

STATE=/bill/bill_ws/src/lara/outputs/baterias/fisica_1000_v3_gazebo/state.json
RESULTS=/bill/bill_ws/src/lara/outputs/baterias/fisica_1000_v3_gazebo/results.tsv
RESUMO=/bill/bill_ws/src/lara/outputs/baterias/fisica_1000_v3_gazebo/resumo.txt
LOG=/tmp/fisica_1000_v3_gazebo_supervisor.log
RUNLOG=/tmp/fisica_1000_v3_gazebo_resume.log
MAX_ATTEMPTS=15
ROUND=0

log() { echo "[$(date +%Y-%m-%d\ %H:%M:%S)] $*" | tee -a "$LOG"; }

is_running() {
  pgrep -f "python3 -u run_blocks.py cmds_fisica_1000" >/dev/null 2>&1
}

status_report() {
  python3 - <<'PY'
import json
from pathlib import Path
s = json.loads(Path("/bill/bill_ws/src/lara/outputs/baterias/fisica_1000_v3_gazebo/state.json").read_text())
tot = sum(b.get("done", 0) for b in s["blocks"].values())
parts = []
for k, v in sorted(s["blocks"].items()):
    parts.append("%s:%s/200/%s" % (k, v.get("done"), v.get("status")))
print(" ".join(parts), "total=%s/1000" % tot)
p = Path("/bill/bill_ws/src/lara/outputs/baterias/fisica_1000_v3_gazebo/results.tsv")
if p.exists():
    print("results_lines=%d" % (len(p.read_text().splitlines()) - 1))
PY
}

all_complete() {
  python3 - <<'PY'
import json, sys
from pathlib import Path
s = json.loads(Path("/bill/bill_ws/src/lara/outputs/baterias/fisica_1000_v3_gazebo/state.json").read_text())
ok = all(b.get("done") == 200 and b.get("status") == "concluido" for b in s["blocks"].values())
p = Path("/bill/bill_ws/src/lara/outputs/baterias/fisica_1000_v3_gazebo/results.tsv")
n = len(p.read_text().splitlines()) - 1 if p.exists() else 0
sys.exit(0 if ok and n >= 1000 else 1)
PY
}

reopen_incomplete() {
  python3 - <<'PY'
import json
from pathlib import Path
p = Path("/bill/bill_ws/src/lara/outputs/baterias/fisica_1000_v3_gazebo/state.json")
s = json.loads(p.read_text())
changed = []
for k, v in sorted(s["blocks"].items()):
    done = v.get("done", 0)
    st = v.get("status")
    if done < 200:
        if st != "pendente":
            v["status"] = "pendente"
            changed.append("%s:%s->pendente (done=%s)" % (k, st, done))
        else:
            changed.append("%s:already pendente (done=%s)" % (k, done))
p.write_text(json.dumps(s, indent=2, ensure_ascii=False) + "\n")
print("\n".join(changed) if changed else "nothing_to_reopen")
PY
}

start_run() {
  ROUND=$((ROUND + 1))
  log "Starting resume round $ROUND (max-attempts=$MAX_ATTEMPTS)"
  echo "" >> "$RUNLOG"
  echo "##### SUPERVISOR ROUND $ROUND $(date -Is) #####" >> "$RUNLOG"
  # shellcheck disable=SC1091
  source /opt/ros/jazzy/setup.bash
  # shellcheck disable=SC1091
  source /bill/bill_ws/install/setup.bash
  cd /bill/bill_ws/scripts
  nohup python3 -u run_blocks.py cmds_fisica_1000.txt \
    --launch sim_lara_vision.launch.py \
    --launch-args "headless:=true rviz:=false speech_seconds_per_word:=0.0 lara_model_path:=/bill/bill_ws/src/lara/models/lara_lora_v3" \
    --block-size 200 \
    --timeout 600 \
    --hard-cap 900 \
    --max-attempts "$MAX_ATTEMPTS" \
    --name fisica_1000_v3_gazebo >> "$RUNLOG" 2>&1 &
  echo $! > /tmp/fisica_resume_run.pid
  log "run_blocks pid=$(cat /tmp/fisica_resume_run.pid)"
  sleep 5
  if ! is_running; then
    log "ERROR: run_blocks failed to start"
    tail -40 "$RUNLOG" | tee -a "$LOG"
    return 1
  fi
  return 0
}

wait_until_idle() {
  log "Waiting for current run_blocks to exit (will NOT interrupt)..."
  while is_running; do
    log "still running: $(status_report | tr '\n' ' ')"
    sleep 600
  done
  log "DONE_OR_DEAD — process exited"
  status_report | tee -a "$LOG"
  if [ -f "$RESUMO" ]; then
    cat "$RESUMO" | tee -a "$LOG" || true
  fi
}

: > "$LOG"
log "=== Supervisor started ==="
log "Will NOT kill existing run_blocks. Current: $(status_report | tr '\n' ' ')"

if is_running; then
  wait_until_idle
else
  log "No run_blocks currently running"
fi

while true; do
  if all_complete; then
    log "SUCCESS: all blocks concluido done=200 and results>=1000"
    status_report | tee -a "$LOG"
    if [ -f "$RESUMO" ]; then
      cat "$RESUMO" | tee -a "$LOG" || true
    fi
    echo SUCCESS_ALL_1000 >> "$LOG"
    exit 0
  fi

  if is_running; then
    log "Unexpected: run_blocks still alive; waiting..."
    wait_until_idle
    continue
  fi

  log "Incomplete battery — reopening unfinished blocks (keeping done)"
  reopen_incomplete | tee -a "$LOG"
  status_report | tee -a "$LOG"

  if ! start_run; then
    log "Start failed; sleeping 120s before retry"
    sleep 120
    continue
  fi

  wait_until_idle
done
