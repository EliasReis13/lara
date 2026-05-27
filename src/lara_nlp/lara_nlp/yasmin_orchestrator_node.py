"""Nó ROS 2 orquestrador: recebe plano JSON da LARA e encadeia estágios E–J.

Inscrito em ``/plano_json``; publica em ``/plano_execucao_fisica``.
Estágios G–I são *stubs* até KB, blackboard YASMIN e motor de BT reais.
Com ``LARA_PIPELINE_TRACE=1``, emite JSON em ``/pipeline/trace``.
"""
from __future__ import annotations

import json
from typing import Any, Dict, Optional, Tuple

from lara_nlp.pipeline_trace import emit_trace, new_trace_id, trace_enabled

import rclpy
from rclpy.node import Node

from std_msgs.msg import String


def _stage_e_parse(raw: str) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """Decodifica o JSON do plano (bloco E)."""
    try:
        return json.loads(raw), None
    except json.JSONDecodeError as e:
        return None, str(e)


def _stage_f_extract(plan: Dict[str, Any]) -> Dict[str, Any]:
    """Extrai intenção e parâmetros (bloco F)."""
    task = (
        plan.get('task') or plan.get('command') or plan.get('intent', '')
    ).lower()
    params: Dict[str, Any] = plan.get('parameters', {})
    if not isinstance(params, dict):
        params = {}
    return {'intent': task, 'parameters': params}


def _stage_g_kb_stub(f_out: Dict[str, Any]) -> Dict[str, Any]:
    """Define placeholder de consulta à base de conhecimento (bloco G)."""
    return {
        'kb_hit': True,
        'notes': 'stub até integração com KB real',
        'intent': f_out.get('intent', ''),
    }


def _stage_h_blackboard(
    plan: Dict[str, Any], f_out: Dict[str, Any], kb: Dict[str, Any]
) -> Dict[str, Any]:
    """Monta snapshot de blackboard de alto nível (bloco H)."""
    return {
        'mission': plan,
        'params': f_out.get('parameters', {}),
        'kb': kb,
    }


def _build_bt_json(task: str, params: dict) -> dict:
    """Gera a árvore de comportamento (BT) mapeando a intenção extraída pelo LLM 
    para as rotinas de hardware reais do robô BILL.
    """
    task = str(task).lower()
    children: list = []

    # Extração de parâmetros (fallback para 'unknown' se a LLM não trouxer)
    # loc = params.get("location", params.get("destination", "unknown"))
    _temp_loc = params.get("location", params.get("destination", "unknown"))
    loc = "operator" if _temp_loc in ["me", "operator", "user", "myself"] else _temp_loc
    obj = params.get("object", params.get("item", params.get("entity", "unknown")))
    tgt = params.get("target", params.get("target_person", "unknown"))

    # Movimentação Simples (Navigation)
    if 'navigate' in task or 'go' in task:
        children.append({'type': 'ACTION', 'name': 'NAVIGATE', 'params': {'location': loc}})
    
    # Busca e Reconhecimento Visual (Vision)
    elif 'search' in task or 'find' in task or 'locate' in task:
        children.extend([
            {'type': 'ACTION', 'name': 'NAVIGATE', 'params': {'location': loc}},
            {'type': 'ACTION', 'name': 'VISION_SEARCH', 'params': {'target': tgt, 'object': obj}}
        ])
        
    # Manipulação Simples (Grasp)
    elif 'grasp' in task or 'get' in task or 'take' in task:
        children.extend([
            {'type': 'ACTION', 'name': 'NAVIGATE', 'params': {'location': loc}},
            {'type': 'ACTION', 'name': 'GRASP', 'params': {'object': obj}}
        ])
        
    # Tarefa Composta: Trazer (Bring/Deliver)
    elif 'bring' in task or 'deliver' in task:
        children.extend([
            {'type': 'ACTION', 'name': 'NAVIGATE', 'params': {'location': loc}},
            {'type': 'ACTION', 'name': 'GRASP', 'params': {'object': obj}},
            {'type': 'ACTION', 'name': 'NAVIGATE', 'params': {'location': 'operator'}} # Retorna ao operador
        ])
        
    # Tarefa Composta: Seguir (Follow/Escort)
    elif 'follow' in task or 'escort' in task:
        children.extend([
            {'type': 'ACTION', 'name': 'NAVIGATE', 'params': {'location': loc}},
            {'type': 'ACTION', 'name': 'VISION_SEARCH', 'params': {'target': tgt}},
            {'type': 'ACTION', 'name': 'FOLLOW', 'params': {'target': tgt}}
        ])
        
    # Tarefas Cognitivas e Contagem (Cognitive/Speech)
    elif 'count' in task:
        children.extend([
            {'type': 'ACTION', 'name': 'NAVIGATE', 'params': {'location': loc}},
            {'type': 'ACTION', 'name': 'VISUAL_COUNT', 'params': {'object': obj}},
            {'type': 'ACTION', 'name': 'SPEECH_ANSWER', 'params': {}}
        ])
    elif 'ask' in task or 'tell' in task or 'query' in task:
        children.append({'type': 'ACTION', 'name': 'COGNITIVE_SPEECH_NODE', 'params': params})
        
    # Fallback (Ação não mapeada)
    else:
        children.append({'type': 'ACTION', 'name': 'UNMAPPED_ACTION', 'params': {'original_task': task}})

    # Se a árvore só tem um nó folha, retorna ele direto
    if len(children) == 1:
        return children[0]
    
    # Se tem mais de um passo, empacota num nó Sequence
    return {'type': 'SEQUENCE', 'children': children}


class YasminOrchestrator(Node):
    """Encadeia parse → extração → KB stub → blackboard → BT → publicação."""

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
    rclpy.shutdown()
