"""Nó ROS 2 orquestrador: recebe plano JSON da LARA e encadeia estágios E–J.

Inscrito em ``/plano_json``; publica em ``/plano_execucao_fisica``.
Trabalha com o **schema estrito** publicado por
``lara_interpretation_node`` (chaves ``intent``, ``source_location``,
``destination_location``, ``target_person``, ``target_object``) e despacha a
Behavior Tree por *intent* canônico, eliminando *Entity Pollution* e
*Priority Inversion*. Estágios G–H permanecem como placeholders até a
integração com KB e blackboard YASMIN reais.

Com ``LARA_PIPELINE_TRACE=1``, emite JSON em ``/pipeline/trace``.
"""
from __future__ import annotations

import json
from typing import Any, Callable, Dict, List, Optional, Tuple

from lara_nlp.pipeline_trace import emit_trace, new_trace_id, trace_enabled

import rclpy
from rclpy.node import Node

from std_msgs.msg import String


# ---------------------------------------------------------------------------
# Contrato estrito (espelhado em lara_interpretation_node).
# ---------------------------------------------------------------------------

#: Conjunto fechado de intents canônicos aceitos no campo ``intent``.
ALLOWED_INTENTS = (
    "NAVIGATE",
    "BRING",
    "ESCORT",
    "FIND",
    "GRASP",
    "INTERACT",
)

#: Pronomes (e variantes) que se referem ao operador humano.
OPERATOR_PRONOUNS = {
    "me", "my", "myself", "i", "self",
    "us", "we", "our",
    "you", "your",
    "them", "they", "their",
    "him", "his", "her", "hers",
    "operator", "user",
}

#: Strings que devem ser tratadas como ``None``.
_NULL_LIKE = {"", "null", "none", "nan", "n/a", "na", "undefined", "unknown"}

#: Alias *legados* tolerados como fallback (caso a mensagem venha de um
#: produtor antigo). Em produção o orquestrador só lê as chaves estritas.
_LEGACY_INTENT_ALIASES: Dict[str, str] = {
    "navigate": "NAVIGATE", "navigate_to": "NAVIGATE", "go": "NAVIGATE",
    "go_to": "NAVIGATE", "move": "NAVIGATE", "drive": "NAVIGATE",
    "bring": "BRING", "deliver": "BRING", "give": "BRING",
    "hand_over": "BRING", "fetch_and_deliver": "BRING",
    "navigate_and_retrieve": "BRING",
    "escort": "ESCORT", "follow": "ESCORT", "guide": "ESCORT",
    "accompany": "ESCORT", "lead": "ESCORT",
    "find": "FIND", "search": "FIND", "search_for": "FIND",
    "locate": "FIND", "look_for": "FIND",
    "grasp": "GRASP", "get": "GRASP", "take": "GRASP", "fetch": "GRASP",
    "pick": "GRASP", "pick_up": "GRASP", "grab": "GRASP",
    "interact": "INTERACT", "speak": "INTERACT", "say": "INTERACT",
    "tell": "INTERACT", "answer": "INTERACT", "count": "INTERACT",
    "greet": "INTERACT", "introduce": "INTERACT", "describe": "INTERACT",
}

_LEGACY_KEY_ALIASES: Dict[str, str] = {
    "object": "target_object", "item": "target_object",
    "entity": "target_object", "object_type": "target_object",
    "item_type": "target_object",
    "person": "target_person", "target": "target_person",
    "name": "target_person", "recipient": "target_person",
    "source": "source_location", "from": "source_location",
    "origin": "source_location", "location": "source_location",
    "room": "source_location",
    "destination": "destination_location", "to": "destination_location",
    "destination_room": "destination_location",
}


# ---------------------------------------------------------------------------
# Normalização defensiva (deve ser idempotente sobre saídas já estritas).
# ---------------------------------------------------------------------------

def _normalize_scalar(value: Any) -> Optional[str]:
    """Converte ``value`` em string normalizada ou ``None``."""
    if value is None:
        return None
    if isinstance(value, list):
        items = [s for s in (_normalize_scalar(v) for v in value) if s]
        return ", ".join(items) if items else None
    if isinstance(value, dict):
        for k in ("name", "value", "label", "id"):
            if k in value:
                return _normalize_scalar(value[k])
        return None
    text = str(value).strip()
    if text.lower() in _NULL_LIKE:
        return None
    return text


def _normalize_location(value: Any) -> Optional[str]:
    """Igual a :func:`_normalize_scalar`, mas pronomes -> ``"operator"``."""
    scalar = _normalize_scalar(value)
    if scalar is None:
        return None
    if scalar.lower() in OPERATOR_PRONOUNS:
        return "operator"
    return scalar


def _canonicalize_intent(value: Any) -> str:
    """Mapeia ``value`` para um intent canônico (default: ``"INTERACT"``)."""
    raw = _normalize_scalar(value)
    if raw is None:
        return "INTERACT"
    key = raw.strip().lower().replace("-", "_").replace(" ", "_")
    upper = key.upper()
    if upper in ALLOWED_INTENTS:
        return upper
    return _LEGACY_INTENT_ALIASES.get(key, "INTERACT")


def _coerce_strict_params(plan: Dict[str, Any]) -> Dict[str, Optional[str]]:
    """Extrai os 4 campos de entidade do plano, tolerando aliases legados."""
    flat: Dict[str, Any] = dict(plan)
    nested = plan.get("parameters")
    if isinstance(nested, dict):
        for k, v in nested.items():
            flat.setdefault(k, v)

    canonical: Dict[str, Any] = {
        "source_location": flat.get("source_location"),
        "destination_location": flat.get("destination_location"),
        "target_person": flat.get("target_person"),
        "target_object": flat.get("target_object"),
    }
    for key, value in flat.items():
        alias = _LEGACY_KEY_ALIASES.get(str(key).strip().lower())
        if alias and canonical.get(alias) in (None, "", "unknown"):
            canonical[alias] = value

    return {
        "source_location": _normalize_location(canonical["source_location"]),
        "destination_location": _normalize_location(
            canonical["destination_location"]
        ),
        "target_person": _normalize_scalar(canonical["target_person"]),
        "target_object": _normalize_scalar(canonical["target_object"]),
    }


# ---------------------------------------------------------------------------
# Pipeline E–H (parsing e snapshot).
# ---------------------------------------------------------------------------

def _stage_e_parse(raw: str) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """Decodifica o JSON do plano (bloco E)."""
    try:
        return json.loads(raw), None
    except json.JSONDecodeError as e:
        return None, str(e)


def _stage_f_extract(plan: Dict[str, Any]) -> Dict[str, Any]:
    """Extrai intent canônico e parâmetros estritos do plano (bloco F)."""
    intent_source = (
        plan.get("intent")
        or plan.get("task")
        or plan.get("command")
        or plan.get("action")
    )
    intent = _canonicalize_intent(intent_source)
    parameters = _coerce_strict_params(plan)
    return {"intent": intent, "parameters": parameters}


def _stage_g_kb_stub(f_out: Dict[str, Any]) -> Dict[str, Any]:
    """Define placeholder de consulta à base de conhecimento (bloco G)."""
    return {
        "kb_hit": True,
        "notes": "stub até integração com KB real",
        "intent": f_out.get("intent", ""),
    }


def _stage_h_blackboard(
    plan: Dict[str, Any],
    f_out: Dict[str, Any],
    kb: Dict[str, Any],
) -> Dict[str, Any]:
    """Monta snapshot de blackboard de alto nível (bloco H)."""
    return {
        "mission": plan,
        "params": f_out.get("parameters", {}),
        "intent": f_out.get("intent", ""),
        "kb": kb,
    }


# ---------------------------------------------------------------------------
# Construção da Behavior Tree (bloco I) – um handler estrito por intent.
# ---------------------------------------------------------------------------

_UNKNOWN_TOKEN = "unknown"


def _action(name: str, **params: Any) -> Dict[str, Any]:
    """Constrói um nó ``ACTION`` com apenas parâmetros não-nulos."""
    return {
        "type": "ACTION",
        "name": name,
        "params": {k: v for k, v in params.items() if v is not None},
    }


def _build_navigate(p: Dict[str, Optional[str]]) -> List[Dict[str, Any]]:
    """``NAVIGATE``: vai ao destino (ou à origem, se não houver destino)."""
    target = p["destination_location"] or p["source_location"] or _UNKNOWN_TOKEN
    return [_action("NAVIGATE", location=target)]


def _build_bring(p: Dict[str, Optional[str]]) -> List[Dict[str, Any]]:
    """``BRING``: NAVIGATE(source) -> GRASP(object) -> NAVIGATE(destination)."""
    children: List[Dict[str, Any]] = []
    if p["source_location"]:
        children.append(_action("NAVIGATE", location=p["source_location"]))
    children.append(
        _action("GRASP", object=p["target_object"] or _UNKNOWN_TOKEN)
    )
    final_dest = p["destination_location"] or "operator"
    children.append(_action("NAVIGATE", location=final_dest))
    return children


def _build_escort(p: Dict[str, Optional[str]]) -> List[Dict[str, Any]]:
    """``ESCORT``: NAVIGATE(source) -> VISION_SEARCH(person) -> FOLLOW(person, destination)."""
    children: List[Dict[str, Any]] = []
    if p["source_location"]:
        children.append(_action("NAVIGATE", location=p["source_location"]))
    person = p["target_person"] or _UNKNOWN_TOKEN
    children.append(_action("VISION_SEARCH", target=person))
    children.append(
        _action("FOLLOW", target=person, destination=p["destination_location"])
    )
    return children


def _build_find(p: Dict[str, Optional[str]]) -> List[Dict[str, Any]]:
    """``FIND``: NAVIGATE(source)? -> VISION_SEARCH(person/object)."""
    children: List[Dict[str, Any]] = []
    if p["source_location"]:
        children.append(_action("NAVIGATE", location=p["source_location"]))
    search = _action(
        "VISION_SEARCH",
        target=p["target_person"],
        object=p["target_object"],
    )
    if not search["params"]:
        search["params"]["target"] = _UNKNOWN_TOKEN
    children.append(search)
    return children


def _build_grasp(p: Dict[str, Optional[str]]) -> List[Dict[str, Any]]:
    """``GRASP``: NAVIGATE(source)? -> GRASP(object)."""
    children: List[Dict[str, Any]] = []
    if p["source_location"]:
        children.append(_action("NAVIGATE", location=p["source_location"]))
    children.append(
        _action("GRASP", object=p["target_object"] or _UNKNOWN_TOKEN)
    )
    return children


def _build_interact(p: Dict[str, Optional[str]]) -> List[Dict[str, Any]]:
    """``INTERACT``: NAVIGATE(source)? -> INTERACT(target_person, target_object)."""
    children: List[Dict[str, Any]] = []
    if p["source_location"]:
        children.append(_action("NAVIGATE", location=p["source_location"]))
    interact = _action(
        "INTERACT",
        target=p["target_person"],
        object=p["target_object"],
    )
    if not interact["params"]:
        interact["params"]["target"] = "operator"
    children.append(interact)
    return children


#: Dispatch estrito: cada intent canônico tem exatamente um construtor.
_INTENT_BUILDERS: Dict[
    str, Callable[[Dict[str, Optional[str]]], List[Dict[str, Any]]]
] = {
    "NAVIGATE": _build_navigate,
    "BRING": _build_bring,
    "ESCORT": _build_escort,
    "FIND": _build_find,
    "GRASP": _build_grasp,
    "INTERACT": _build_interact,
}


def _build_bt_json(intent: str, params: Dict[str, Any]) -> Dict[str, Any]:
    """Constrói a Behavior Tree para um intent canônico e parâmetros estritos.

    Args:
        intent: Um valor de :data:`ALLOWED_INTENTS`. Se não bater, recai em
            ``INTERACT`` como fallback seguro.
        params: Dicionário possivelmente vindo do estágio F. É renormalizado
            internamente para garantir presença das 4 chaves estritas e
            substituição de pronomes nas chaves de localização.

    Returns:
        Um nó ``ACTION`` único se a árvore tiver só um filho; caso contrário,
        um nó ``SEQUENCE`` envolvendo os filhos. O formato é o mesmo
        consumido por ``lara_nlp.core.agente_bt.montar_arvore_recursiva``.
    """
    canonical_intent = _canonicalize_intent(intent)
    strict_params = _coerce_strict_params(params if isinstance(params, dict) else {})

    builder = _INTENT_BUILDERS.get(canonical_intent, _build_interact)
    children = builder(strict_params)

    if len(children) == 1:
        return children[0]
    return {"type": "SEQUENCE", "children": children}


class YasminOrchestrator(Node):
    """Encadeia parse -> extração -> KB stub -> blackboard -> BT -> publicação."""

    def __init__(self) -> None:
        """Cria assinaturas ROS e publicador do plano de execução física."""
        super().__init__('yasmin_orchestrator')
        self.subscription = self.create_subscription(
            String, '/plano_json', self.listener_callback, 10
        )
        self._pub_exec = self.create_publisher(
            String, '/plano_execucao_fisica', 10)
        self.get_logger().info(
            'Orquestrador YASMIN iniciado. Aguardando planos em /plano_json...'
        )

    def listener_callback(self, msg: String) -> None:
        """Pipeline E–J com rastreio opcional."""
        trace_id = new_trace_id() if trace_enabled() else None
        try:
            plan, err = _stage_e_parse(msg.data)
            emit_trace(
                self,
                'E_parse_plano',
                entrada=msg.data,
                saida=plan if plan is not None else err,
                ok=plan is not None,
                trace_id=trace_id,
            )
            if err or plan is None:
                self.get_logger().error(
                    f'JSON inválido no Orquestrador: {err}')
                return

            f_out = _stage_f_extract(plan)
            emit_trace(
                self,
                'F_extracao',
                entrada=plan,
                saida=f_out,
                ok=True,
                trace_id=trace_id,
            )

            g_out = _stage_g_kb_stub(f_out)
            emit_trace(
                self,
                'G_kb_stub',
                entrada=f_out,
                saida=g_out,
                ok=True,
                trace_id=trace_id,
            )

            h_out = _stage_h_blackboard(plan, f_out, g_out)
            emit_trace(
                self,
                'H_blackboard',
                entrada=g_out,
                saida=h_out,
                ok=True,
                trace_id=trace_id,
            )

            i_out = _build_bt_json(f_out['intent'], f_out['parameters'])
            emit_trace(
                self,
                'I_behavior_tree',
                entrada=h_out,
                saida=i_out,
                ok=True,
                trace_id=trace_id,
            )

            final_payload: Dict[str, Any] = {
                'behavior_tree': i_out,
                'blackboard_snapshot': h_out,
                'source_plan': plan,
            }
            out = String()
            out.data = json.dumps(final_payload, ensure_ascii=False)
            self._pub_exec.publish(out)

            emit_trace(
                self,
                'J_plano_execucao_fisica',
                entrada=final_payload,
                saida='published /plano_execucao_fisica',
                ok=True,
                trace_id=trace_id,
            )

            self.get_logger().info(
                f"Plano físico publicado com sucesso para a intenção: '{f_out['intent']}'"
            )

        except Exception as e:
            emit_trace(
                self,
                'E_J_pipeline',
                entrada=msg.data,
                saida=str(e),
                ok=False,
                trace_id=trace_id,
            )
            self.get_logger().error(f'Erro no Orquestrador: {e}')

    def _dispatch_routine(
        self, routine: str, params: Dict[str, Any], intent: str
    ) -> None:
        """Mantém logs de despacho por rotina (Nav2, limpeza, etc.)."""
        if routine == 'nav':
            self.trigger_navigation(params)
        elif routine == 'clean':
            self.trigger_cleaning_routine(params)
        elif routine == 'vision':
            self.trigger_vision_routine(params)
        elif routine == 'speech':
            self.trigger_speech(params)
        else:
            self.get_logger().warning(
                f'Tarefa "{intent}" não mapeada no YASMIN.'
            )

    def trigger_navigation(self, params: Dict[str, Any]) -> None:
        """Registra despacho de navegação (ex.: destino em ``params``)."""
        location = params.get('location', 'room')
        self.get_logger().info(f'[YASMIN] Acionando Nav2 para: {location}')

    def trigger_cleaning_routine(self, params: Dict[str, Any]) -> None:
        """Registra rotina de limpeza / lixo."""
        obj = params.get('object', 'trash')
        self.get_logger().info(f'[YASMIN] Iniciando rotina de limpeza: {obj}')

    def trigger_vision_routine(self, params: Dict[str, Any]) -> None:
        """Registra busca visual por objeto alvo."""
        obj = params.get('object') or params.get('item', 'target')
        self.get_logger().info(f'[YASMIN] Iniciando busca visual por: {obj}')

    def trigger_speech(self, params: Dict[str, Any]) -> None:
        """Registra fala sintetizada / texto a pronunciar."""
        msg = params.get('message') or params.get('text', 'Hello')
        self.get_logger().info(f'[ROBOT] Falando: "{msg}"')


def main() -> None:
    """Ponto de entrada do executável ``orchestrator_node``."""
    rclpy.init()
    node = YasminOrchestrator()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()
