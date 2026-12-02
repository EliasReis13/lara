"""Nó ROS 2 orquestrador: serviço OrchestrateCommand + side-effect para BT.

Expõe ``/lara_nlp/orchestrate`` (:class:`lara_interfaces.srv.OrchestrateCommand`).
O cliente envia ``plan_json``; o nó executa o pipeline E–J e devolve
``execution_plan`` ou ``rejection_reason``. Em paralelo publica o efeito
colateral em ``/plano_execucao_fisica`` (sucesso) ou ``/plano_rejeitado``
(falha do Validation Gate) para o ``behavior_tree_executor``.

Trabalha com o **schema estrito** definido em :mod:`lara_nlp.schema` (chaves
``intent``, ``source_location``, ``destination_location``, ``target_person``,
``target_object``) e despacha a Behavior Tree por *intent* canônico.

Sprint 2 adicionou dois estágios entre F (extração) e I (construção da BT):

* **F.5 — Validation Gate** (HARD): verifica campos obrigatórios por intent.
* **F.6 — KB Validation** (SOFT): se ``LARA_KB_VALIDATION=true``, confronta
  entidades com o vocabulário GPSR.

Com ``LARA_PIPELINE_TRACE=1``, emite JSON em ``/pipeline/trace``.
"""
from __future__ import annotations

import json
from typing import Any, Dict, List, Optional, Set

from lara_interfaces.srv import OrchestrateCommand

from lara_nlp.orchestration import (
    KB_VALIDATION_ENABLED,
    build_bt_json,
    _load_competition_kb,
    _stage_e_parse,
    _stage_f_extract,
    _stage_g_kb_stub,
    _stage_h_blackboard,
    _validate_completeness,
    _validate_kb,
    _validate_semantic,
)
from lara_nlp.pipeline_trace import emit_trace, new_trace_id, trace_enabled

import rclpy
from rclpy.node import Node

from std_msgs.msg import String


#: Nome do serviço ROS 2 de orquestração.
ORCHESTRATE_SERVICE = "/lara_nlp/orchestrate"


class YasminOrchestrator(Node):
    """Encadeia parse -> extração -> validation -> KB -> BT via serviço."""

    def __init__(self) -> None:
        """Cria serviço ROS, publishers de side-effect e tenta carregar o KB."""
        super().__init__('yasmin_orchestrator')

        self._srv = self.create_service(
            OrchestrateCommand, ORCHESTRATE_SERVICE, self.handle_orchestrate)
        self._pub_exec = self.create_publisher(
            String, '/plano_execucao_fisica', 10)
        self._pub_rejected = self.create_publisher(
            String, '/plano_rejeitado', 10)

        self._kb: Optional[Dict[str, Set[str]]] = None
        if KB_VALIDATION_ENABLED:
            self._kb = _load_competition_kb()
            if self._kb is None:
                self.get_logger().warning(
                    "LARA_KB_VALIDATION=true mas o vocabulário GPSR não foi "
                    "encontrado em CommandGenerator/data/. KB-validation "
                    "ficará DESLIGADA neste run."
                )
            else:
                self.get_logger().info(
                    f"KB carregada: people={len(self._kb['people'])}, "
                    f"rooms={len(self._kb['rooms'])}, "
                    f"locations={len(self._kb['locations'])}, "
                    f"objects={len(self._kb['objects'])}."
                )
        else:
            self.get_logger().info(
                "KB-validation desativada (use LARA_KB_VALIDATION=true para ativar)."
            )

        self.get_logger().info(
            f'Orquestrador YASMIN iniciado. Serviço {ORCHESTRATE_SERVICE} ativo.'
        )

    def handle_orchestrate(
        self,
        request: OrchestrateCommand.Request,
        response: OrchestrateCommand.Response,
    ) -> OrchestrateCommand.Response:
        """Pipeline E–J com rastreio opcional; preenche a resposta do serviço."""
        trace_id = new_trace_id() if trace_enabled() else None
        response.execution_plan = ""
        response.success = False
        response.rejection_reason = ""

        try:
            plan, err = _stage_e_parse(request.plan_json)
            emit_trace(
                self,
                'E_parse_plano',
                entrada=request.plan_json,
                saida=plan if plan is not None else err,
                ok=plan is not None,
                trace_id=trace_id,
            )
            if err or plan is None:
                self.get_logger().error(
                    f'JSON inválido no Orquestrador: {err}')
                response.rejection_reason = f'invalid_json: {err}'
                return response

            f_out = _stage_f_extract(plan, self._kb)
            emit_trace(
                self,
                'F_extracao',
                entrada=plan,
                saida=f_out,
                ok=True,
                trace_id=trace_id,
            )

            sub_plans = f_out.get("plans")
            if isinstance(sub_plans, list) and len(sub_plans) > 1:
                all_violations: List[Dict[str, Any]] = []
                for sp in sub_plans:
                    all_violations.extend(
                        _validate_completeness(
                            sp["intent"], sp["parameters"])
                    )
                violations = all_violations
            else:
                violations = _validate_completeness(
                    f_out['intent'], f_out['parameters'])
            emit_trace(
                self,
                'F5_validation_gate',
                entrada=f_out,
                saida={'violations': violations},
                ok=not violations,
                trace_id=trace_id,
            )
            if violations:
                rejection_payload = self._publish_rejection(
                    plan, f_out, violations, trace_id)
                response.rejection_reason = json.dumps(
                    rejection_payload, ensure_ascii=False)
                return response

            kb_warnings = _validate_kb(f_out['parameters'], self._kb)
            semantic_warnings = _validate_semantic(
                f_out['parameters'], self._kb)
            if isinstance(sub_plans, list):
                for sp in sub_plans:
                    kb_warnings.extend(
                        _validate_kb(sp["parameters"], self._kb))
                    semantic_warnings.extend(
                        _validate_semantic(sp["parameters"], self._kb))
            kb_warnings.extend(semantic_warnings)
            emit_trace(
                self,
                'F6_kb_validation',
                entrada=f_out['parameters'],
                saida={
                    'enabled': self._kb is not None,
                    'warnings': kb_warnings,
                },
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

            i_out = build_bt_json(
                f_out['intent'], f_out['parameters'], f_out)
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
                'warnings': kb_warnings,
            }
            out = String()
            out.data = json.dumps(final_payload, ensure_ascii=False)
            self._pub_exec.publish(out)

            response.execution_plan = out.data
            response.success = True
            response.rejection_reason = ""

            emit_trace(
                self,
                'J_plano_execucao_fisica',
                entrada=final_payload,
                saida=f'published /plano_execucao_fisica + responded {ORCHESTRATE_SERVICE}',
                ok=True,
                trace_id=trace_id,
            )

            warn_note = (
                f" (com {len(kb_warnings)} warning(s) KB)"
                if kb_warnings else ""
            )
            self.get_logger().info(
                f"Plano físico publicado com sucesso para a intenção: "
                f"'{f_out['intent']}'{warn_note}"
            )

        except Exception as e:
            emit_trace(
                self,
                'E_J_pipeline',
                entrada=request.plan_json,
                saida=str(e),
                ok=False,
                trace_id=trace_id,
            )
            self.get_logger().error(f'Erro no Orquestrador: {e}')
            response.rejection_reason = str(e)

        return response

    def _publish_rejection(
        self,
        plan: Dict[str, Any],
        f_out: Dict[str, Any],
        violations: List[Dict[str, Any]],
        trace_id: Optional[str],
    ) -> Dict[str, Any]:
        """Emite plano rejeitado em ``/plano_rejeitado`` e devolve o payload.

        O payload contém o plano original, o intent canônico extraído e o
        detalhamento das violações de completude — material suficiente para
        um nó de *clarification* (Sprint 3) pedir ao usuário o campo
        faltante.
        """
        rejection_payload = {
            'reason': 'incomplete_plan',
            'intent': f_out['intent'],
            'parameters': f_out['parameters'],
            'violations': violations,
            'source_plan': plan,
        }
        msg = String()
        msg.data = json.dumps(rejection_payload, ensure_ascii=False)
        self._pub_rejected.publish(msg)

        emit_trace(
            self,
            'F5_rejection',
            entrada=f_out,
            saida=rejection_payload,
            ok=False,
            trace_id=trace_id,
        )

        missing_summary = "; ".join(
            f"{v['rule']}({','.join(v['missing'])})" for v in violations
        )
        self.get_logger().warning(
            f"Plano REJEITADO (intent={f_out['intent']}): {missing_summary}."
        )
        return rejection_payload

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


if __name__ == '__main__':
    main()
