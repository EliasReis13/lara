"""Executor assíncrono de Behavior Tree integrado ao ciclo de vida do ROS 2.

Recebe planos JSON em ``/plano_execucao_fisica`` produzidos pelo
``yasmin_orchestrator_node``, monta a Behavior Tree com ``py_trees`` e a
executa via *tick-tock* não-bloqueante, ancorado num ``rclpy.Timer``.

Principais melhorias arquiteturais em relação à versão inicial:

* **Sem ``while True`` / ``time.sleep``**: o tick é feito por um Timer ROS 2,
  liberando o executor para outros callbacks (cancelamento, novos planos,
  trace, etc.).
* **Timeout de missão**: a raiz é sempre envolvida por um
  ``py_trees.decorators.Timeout`` configurável (default 60 s) — se uma ação
  ficar presa em ``RUNNING`` mais tempo que isso, a árvore é abortada
  graciosamente em vez de travar o robô.
* **Fila + cancelamento**: um novo plano interrompe a missão atual em vez
  de ser silenciosamente descartado. O comportamento é configurável.
* **Recursão preparada para Action Servers**: ``montar_arvore_recursiva``
  já reconhece ``SEQUENCE``, ``SELECTOR``, ``PARALLEL``, ``RETRY``,
  ``TIMEOUT`` e ``ACTION``, abrindo caminho para o orquestrador embrulhar
  ações físicas em Retry/Timeout no Sprint seguinte.
"""
from __future__ import annotations

import json
import os
import time
from typing import Any, Dict, Optional

import py_trees
import rclpy
from rclpy.node import Node
from std_msgs.msg import String


#: Período (em segundos) entre ticks da BT. Análogo ao ciclo de controle.
BT_TICK_PERIOD_S = float(os.environ.get("LARA_BT_TICK_PERIOD_S", "0.5"))

#: Timeout duro de uma missão inteira (em segundos). Acima disso, FAIL.
BT_MISSION_TIMEOUT_S = float(os.environ.get("LARA_BT_MISSION_TIMEOUT_S", "60"))

#: Se ``true``, novos planos interrompem a missão atual; senão, ignoram.
_PREEMPT_ENV = os.environ.get("LARA_BT_PREEMPT", "true").strip().lower()
BT_PREEMPT_ON_NEW_PLAN = _PREEMPT_ENV in ("1", "true", "yes", "on")


class AcaoFisica(py_trees.behaviour.Behaviour):
    """Stub de ação física do robô.

    Hoje simula latência com ``time.sleep`` e retorna ``SUCCESS``. Quando
    plugar Nav2/Visão, sobrescreva ``initialise`` (envio do goal) e
    ``update`` (consulta do estado). O resto da árvore continuará funcionando
    sem mudanças, porque o tick-tock já tolera ``RUNNING``.
    """

    def __init__(self, name: str, params: Dict[str, Any]) -> None:
        super().__init__(name=name)
        self.params = params

    def update(self) -> py_trees.common.Status:
        """Simula a execução da ação física e retorna ``SUCCESS``.

        ATENÇÃO: ``time.sleep`` aqui é placeholder de hardware. Quando
        substituir por Action Server real, NÃO bloqueie no ``update``; em
        vez disso retorne ``RUNNING`` até o feedback chegar.
        """
        print(f"[EXECUTING] {self.name} | Parâmetros: {self.params}")
        time.sleep(1.5)
        return py_trees.common.Status.SUCCESS


# ---------------------------------------------------------------------------
# Construção recursiva da BT a partir do JSON do orquestrador.
# ---------------------------------------------------------------------------

def _children(dados: dict) -> list:
    """Constrói recursivamente os filhos declarados em ``dados['children']``."""
    return [montar_arvore_recursiva(c) for c in dados.get("children", [])]


def montar_arvore_recursiva(dados: dict) -> py_trees.behaviour.Behaviour:
    """Monta recursivamente a BT executável a partir do JSON do orquestrador.

    Tipos suportados:
        * ``ACTION``  -> :class:`AcaoFisica`
        * ``SEQUENCE`` -> ``py_trees.composites.Sequence`` (memory=True)
        * ``SELECTOR`` -> ``py_trees.composites.Selector`` (memory=True)
        * ``PARALLEL`` -> ``py_trees.composites.Parallel`` (SuccessOnAll)
        * ``RETRY``   -> ``py_trees.decorators.Retry`` (``max_attempts``)
        * ``TIMEOUT`` -> ``py_trees.decorators.Timeout`` (``duration_s``)
    """
    tipo = str(dados.get("type", "")).upper()

    if tipo == "ACTION":
        return AcaoFisica(
            name=dados.get("name", "UnknownAction"),
            params=dados.get("params", {}) or {},
        )

    if tipo == "SEQUENCE":
        seq = py_trees.composites.Sequence(name="Sequence", memory=True)
        for child in _children(dados):
            seq.add_child(child)
        return seq

    if tipo == "SELECTOR":
        sel = py_trees.composites.Selector(name="Selector", memory=True)
        for child in _children(dados):
            sel.add_child(child)
        return sel

    if tipo == "PARALLEL":
        par = py_trees.composites.Parallel(
            name="Parallel",
            policy=py_trees.common.ParallelPolicy.SuccessOnAll(synchronise=False),
        )
        for child in _children(dados):
            par.add_child(child)
        return par

    if tipo == "RETRY":
        child_json = dados.get("child")
        if child_json is None:
            return py_trees.behaviours.Failure(name="Retry/MissingChild")
        return py_trees.decorators.Retry(
            name=dados.get("name", "Retry"),
            child=montar_arvore_recursiva(child_json),
            num_failures=int(dados.get("max_attempts", 3)),
        )

    if tipo == "TIMEOUT":
        child_json = dados.get("child")
        if child_json is None:
            return py_trees.behaviours.Failure(name="Timeout/MissingChild")
        return py_trees.decorators.Timeout(
            name=dados.get("name", "Timeout"),
            child=montar_arvore_recursiva(child_json),
            duration=float(dados.get("duration_s", 30.0)),
        )

    return py_trees.behaviours.Success(name="Empty/Unknown")


def _wrap_with_mission_timeout(
    raiz: py_trees.behaviour.Behaviour,
    duration_s: float,
) -> py_trees.behaviour.Behaviour:
    """Envolve ``raiz`` num decorator ``Timeout`` de segurança.

    Garante que NENHUMA missão fique presa indefinidamente — se algum
    ``ACTION`` real retornar ``RUNNING`` por mais que ``duration_s``, o
    decorator devolve ``FAILURE`` e o post-tick handler encerra a missão.
    """
    return py_trees.decorators.Timeout(
        name=f"MissionTimeout[{duration_s:.0f}s]",
        child=raiz,
        duration=duration_s,
    )


# ---------------------------------------------------------------------------
# Nó ROS 2: tick assíncrono + cancelamento + fila opcional.
# ---------------------------------------------------------------------------

class BehaviorTreeExecutorNode(Node):
    """Executor assíncrono. NÃO bloqueia o executor ROS durante a missão."""

    def __init__(self) -> None:
        super().__init__('behavior_tree_executor')

        self.subscription = self.create_subscription(
            String,
            '/plano_execucao_fisica',
            self.plano_callback,
            10,
        )

        self._status_pub = self.create_publisher(
            String, '/bt_status', 10)

        self._tree: Optional[py_trees.trees.BehaviourTree] = None
        self._tick_timer = None
        self._dead_timers = []
        self._mission_id: int = 0

        self.get_logger().info(
            f"Motor de Behavior Trees pronto! Tick={BT_TICK_PERIOD_S}s, "
            f"MissionTimeout={BT_MISSION_TIMEOUT_S}s, "
            f"Preempt={'on' if BT_PREEMPT_ON_NEW_PLAN else 'off'}. "
            "Aguardando missões físicas..."
        )

    # -- entrada ------------------------------------------------------------

    def plano_callback(self, msg: String) -> None:
        """Recebe um novo plano físico e inicia/preempta a missão atual."""
        self._reap_dead_timers()
        if self._tree is not None:
            if not BT_PREEMPT_ON_NEW_PLAN:
                self.get_logger().warning(
                    'Já existe missão ativa e LARA_BT_PREEMPT=false. '
                    'Plano ignorado.'
                )
                return
            self.get_logger().warning(
                'Novo plano recebido — preemptando missão em andamento.'
            )
            self._stop_tree(reason="preempted")

        try:
            payload = json.loads(msg.data)
        except json.JSONDecodeError as e:
            self.get_logger().error(
                f'JSON inválido em /plano_execucao_fisica: {e}'
            )
            return

        bt_json = payload.get('behavior_tree')
        if not bt_json:
            self.get_logger().error(
                'Nenhuma Behavior Tree encontrada no payload.'
            )
            return

        try:
            raiz_bruta = montar_arvore_recursiva(bt_json)
        except Exception as e:
            self.get_logger().error(
                f'Falha montando a Behavior Tree: {e}'
            )
            return

        raiz = _wrap_with_mission_timeout(raiz_bruta, BT_MISSION_TIMEOUT_S)
        self._tree = py_trees.trees.BehaviourTree(raiz)
        self._tree.add_post_tick_handler(self._on_post_tick)

        try:
            self._tree.setup(timeout=5.0)
        except Exception as e:
            self.get_logger().error(f'setup() da BT falhou: {e}')
            self._tree = None
            return

        self._mission_id += 1
        self._publish_status(f'STARTED mission_id={self._mission_id}')
        self.get_logger().info(
            f"--- Missão #{self._mission_id} iniciada (tick assíncrono) ---"
        )

        self._tick_timer = self.create_timer(
            BT_TICK_PERIOD_S, self._tick_once
        )

    # -- tick-tock assíncrono ----------------------------------------------

    def _tick_once(self) -> None:
        if self._tree is None:
            return
        try:
            self._tree.tick()
        except Exception as e:
            self.get_logger().error(f'Exceção durante tick: {e}')
            self._stop_tree(reason="exception")

    def _on_post_tick(self, tree: py_trees.trees.BehaviourTree) -> None:
        """Handler chamado pelo py_trees após cada tick."""
        status = tree.root.status
        if status == py_trees.common.Status.SUCCESS:
            self.get_logger().info("MISSÃO CONCLUÍDA COM SUCESSO!")
            self._publish_status(
                f'SUCCESS mission_id={self._mission_id}')
            self._stop_tree(reason="success")
        elif status == py_trees.common.Status.FAILURE:
            self.get_logger().error(
                "FALHA NA EXECUÇÃO DA MISSÃO "
                "(timeout, bloqueio físico ou ação inválida)."
            )
            self._publish_status(
                f'FAILURE mission_id={self._mission_id}')
            self._stop_tree(reason="failure")

    # -- encerramento -------------------------------------------------------

    def _stop_tree(self, reason: str) -> None:
        """Cancela o timer de tick e libera a árvore atual.

        Não chama ``destroy_timer`` aqui: este método corre a partir do
        callback do próprio timer (``_tick_once`` -> post-tick), e destruir
        o handle nesse contexto é um *use-after-free* conhecido no rclpy.
        O timer cancelado fica em ``_dead_timers`` e só é destruído em
        :meth:`_reap_dead_timers`, fora da pilha do callback.
        """
        if self._tick_timer is not None:
            self._tick_timer.cancel()
            self._dead_timers.append(self._tick_timer)
            self._tick_timer = None

        if self._tree is not None:
            try:
                self._tree.interrupt()
                self._tree.shutdown()
            except Exception:
                pass
            self._tree = None

        self.get_logger().info(f"BT parada (reason={reason}).")

    def _reap_dead_timers(self) -> None:
        """Destrói timers já cancelados, fora do callback que os disparou."""
        for timer in self._dead_timers:
            try:
                self.destroy_timer(timer)
            except Exception:
                pass
        self._dead_timers.clear()

    def destroy_node(self) -> bool:
        """Garante limpeza do tick timer antes de destruir o nó ROS."""
        self._stop_tree(reason="node_destroy")
        self._reap_dead_timers()
        return super().destroy_node()

    # -- utilidades ---------------------------------------------------------

    def _publish_status(self, payload: str) -> None:
        msg = String()
        msg.data = payload
        self._status_pub.publish(msg)


def main(args=None) -> None:
    """Ponto de entrada do executável."""
    rclpy.init(args=args)
    node = BehaviorTreeExecutorNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        try:
            node.destroy_node()
        except Exception:
            pass
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
