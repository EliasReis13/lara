"""Waypoints de navegação no frame ``map`` (Nav2 / SLAM).

Convenção (sim ``sim_lara_nav``)
--------------------------------
* Origem do ``map`` ≈ pose do robô quando o SLAM arranca (spawn Gazebo
  ``(0, 0)``, yaw ≈ ``π/2``).
* ``go_to_location`` e LARA usam **apenas** estas poses — o Gazebo 3D não
  define cômodos automaticamente.
* Coordenadas Gazebo ``world`` ≠ ``map``. Sempre calibrar no RViz
  (Fixed Frame = ``map``), nunca copiar poses do editor Gazebo sem
  transformar.

Calibração (obrigatória para a arena / retângulo amarelo)
---------------------------------------------------------
1. Subir ``sim_lara_nav`` e esperar ``Go To Location Node has started``.
2. No RViz: Fixed Frame = ``map``; ferramenta **2D Goal Pose** no chão
   **livre** em frente ao local (ex.: cozinha amarela), não em cima do
   móvel.
3. Noutro terminal::

       ros2 run mission_control calibrate_locations --ros-args \\
         -p location_name:=kitchen -p use_sim_time:=true

4. Clicar o goal no RViz; o script imprime o snippet e atualiza
   ``config/locations_calibrated.yaml``.
5. ``colcon build --packages-select mission_control --symlink-install``
   (ou reiniciar ``go_to_location``) e validar com::

       ros2 service call /go_to_location bill_interfaces/srv/GoToLocationSrv \\
         "{location_name: 'kitchen'}"

Critério de sucesso: robô **fisicamente** no local no Gazebo, não só
``Goal succeeded`` nos logs (tolerância Nav2 pode aceitar ~0.2 m).
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Dict, Optional

from geometry_msgs.msg import Point, Pose, Quaternion
from ament_index_python.packages import get_package_share_directory


def yaw_to_quat(yaw: float) -> Quaternion:
    """Yaw (rad) no plano XY → quaternion (z, w) para PoseStamped Nav2."""
    return Quaternion(
        x=0.0,
        y=0.0,
        z=math.sin(yaw / 2.0),
        w=math.cos(yaw / 2.0),
    )


def pose_xy(x: float, y: float, yaw: float = 0.0) -> Pose:
    """Pose 2D no frame ``map`` (z=0)."""
    return Pose(
        position=Point(x=float(x), y=float(y), z=0.0),
        orientation=yaw_to_quat(yaw),
    )


# ---------------------------------------------------------------------------
# Planta arena_env. O robô nasce em world (0, 0) com yaw π/2 (porta no
# banner), logo o frame ``map`` do SLAM fica rodado 90° face ao world:
#
#     map_x = world_y        map_y = -world_x        map_yaw = world_yaw - π/2
#
# Vista de cima (world): +Y ← esquerda, -X ↓ baixo; R = spawn/porta.
#
#   ┌──────────────┬──────────────┐
#   │ VERDE sala   │ ROXO jantar  R   sofá world (-1.2, 7.3)
#   │ living_room  │ dining/table │   mesa jantar world (-1.9, 2.3)
#   ├──────────────┼──────────────┤
#   │ AZUL quarto  │ VERMELHO     │   cama world (-6.2, 6.6)
#   │ bedroom      │ cozinha      │   bancada/geladeira world (-8.6, 1.4..4.6)
#   └──────────────┴──────────────┘
#
# Poses = chão livre com folga ≥0.67 m, medidas nas meshes da arena
# (ESTIMATE). Calibrar no RViz com calibrate_locations se precisar de rigor.
# ---------------------------------------------------------------------------

_YAW_PLUS_Y = math.pi / 2.0   # enfrentar +Y
_YAW_PLUS_X = 0.0
_YAW_MINUS_X = math.pi
_YAW_MINUS_Y = -math.pi / 2.0

# Nome → (x, y, yaw, status)
_SIM_DEFAULTS = {
    # --- VERMELHO: cozinha — world (-6.5, 1.4), de frente para a bancada ---
    # Em 7.2 o costmap inflado deixava o robô sem caminho de saída.
    "kitchen": (1.40, 6.50, _YAW_PLUS_Y, "ESTIMATE"),
    "shelf cozinha": (1.40, 6.50, _YAW_PLUS_Y, "ESTIMATE"),
    # --- VERDE: sala — world (-1.3, 5.6), de frente para o sofá ---
    "living_room": (5.60, 1.30, _YAW_PLUS_X, "ESTIMATE"),
    "reception": (5.60, 1.30, _YAW_PLUS_X, "ESTIMATE"),
    # --- AZUL: quarto — world (-4.6, 5.6), de frente para a cama ---
    "bedroom": (5.60, 4.60, _YAW_PLUS_Y, "ESTIMATE"),
    "home": (5.60, 4.60, _YAW_PLUS_Y, "ESTIMATE"),  # alias GPSR bedroom→home
    "meeting_room": (5.60, 4.60, _YAW_PLUS_Y, "ESTIMATE"),
    # --- ROXO: jantar — world (-0.3, 2.9), ao lado da mesa ---
    "dining_room": (2.90, 0.30, _YAW_PLUS_Y, "ESTIMATE"),
    "table": (2.90, 0.30, _YAW_PLUS_Y, "ESTIMATE"),
    "mesa_nav": (-1.50, -0.20, _YAW_PLUS_X, "ESTIMATE"),  # escrivaninha (azul)
    # --- Pontos de missão / portas ---
    "instruction_point": (0.0, 0.0, _YAW_PLUS_Y, "ESTIMATE"),
    "operator": (0.0, 0.0, _YAW_PLUS_Y, "ESTIMATE"),
    "entrance_door": (0.0, -1.50, _YAW_MINUS_Y, "ESTIMATE"),
    "exit door": (0.0, -1.50, _YAW_MINUS_Y, "ESTIMATE"),
    "shelf": (2.20, 0.50, _YAW_PLUS_X, "ESTIMATE"),
    # Inspeção / legado
    "waypointA": (0.894551, -0.136319, math.pi, "LEGACY"),
    "waypointB": (0.894551, -0.136319, 0.0, "LEGACY"),
    "waypointC": (4.97235, -0.33222, -math.pi / 2.0, "LEGACY"),
}


def _load_calibrated_overlay() -> Dict[str, Pose]:
    """Carrega ``locations_calibrated.yaml`` se existir (share ou source)."""
    candidates: list[Path] = []
    try:
        share = Path(get_package_share_directory("mission_control"))
        candidates.append(share / "config" / "locations_calibrated.yaml")
    except Exception:  # noqa: BLE001 — pacote ainda não instalado
        pass
    # Source tree (symlink-install / edição direta)
    here = Path(__file__).resolve().parent.parent
    candidates.append(here / "config" / "locations_calibrated.yaml")

    for path in candidates:
        if not path.is_file():
            continue
        try:
            import yaml  # type: ignore
        except ImportError:
            break
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        out: Dict[str, Pose] = {}
        for name, entry in (data.get("locations") or {}).items():
            if not isinstance(entry, dict):
                continue
            x = float(entry["x"])
            y = float(entry["y"])
            yaw = float(entry.get("yaw", 0.0))
            out[str(name)] = pose_xy(x, y, yaw)
        if out:
            return out
    return {}


def _build_locations() -> Dict[str, Pose]:
    locs = {
        name: pose_xy(x, y, yaw)
        for name, (x, y, yaw, _status) in _SIM_DEFAULTS.items()
    }
    # Overlay calibrado sobrescreve defaults (boa prática: não editar a mão
    # os defaults a cada sessão; gravar YAML via calibrate_locations).
    locs.update(_load_calibrated_overlay())
    return locs


locations: Dict[str, Pose] = _build_locations()


def get_location(name: str) -> Optional[Pose]:
    """Lookup por nome exato (após aliases em ``lara_support``)."""
    return locations.get(name)


def location_status_report() -> str:
    """Texto de diagnóstico: defaults vs overlay."""
    overlay = _load_calibrated_overlay()
    lines = ["locations frame=map"]
    for name, (x, y, yaw, status) in sorted(_SIM_DEFAULTS.items()):
        tag = "CALIBRATED(overlay)" if name in overlay else status
        p = locations[name]
        lines.append(
            f"  {name:20s}  x={p.position.x:7.3f} y={p.position.y:7.3f}  "
            f"yaw={yaw:6.3f}  [{tag}]"
        )
    return "\n".join(lines)
