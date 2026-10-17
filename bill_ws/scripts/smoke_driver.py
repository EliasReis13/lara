"""Envia comandos para /lara/text_command e espera cada missão terminar.

Uso::

    python3 smoke_driver.py cmds.txt [timeout_s] [hard_cap_s]

``timeout_s`` (padrão 300): se a missão passar desse tempo ela é marcada como
TIMEOUT, mas o driver continua esperando SUCCESS/FAILURE (até ``hard_cap_s``)
antes de mandar o próximo comando — sem isso o mission_control enfileira o
seguinte e os resultados ficam deslocados.

``hard_cap_s`` (padrão max(3 × timeout, 900)): tempo máximo absoluto por
missão; esgotado, o driver aborta a bateria com STUCK.

O arquivo de comandos aceita linhas em branco e comentários com ``#``::

    # navegação simples
    go to the kitchen
    navigate to the living room
    # navegação + objeto
    go to the shelf and identify the items on it

A saída é uma linha por comando::

    [    SUCCESS mission_id=1]   47.8s  'go to the kitchen'  speech=[]
    TOTAL: 3/5 SUCCESS

Pré-requisito: ``rclpy`` acessível (rodar dentro do container ROS).
"""
import re
import sys
import time

import rclpy
from rclpy.node import Node
from std_msgs.msg import String

_STATUS_RE = re.compile(r'^(STARTED|SUCCESS|FAILURE)\s+mission_id=(\d+)')


class Driver(Node):
    def __init__(self):
        super().__init__('smoke_driver')
        self.pub = self.create_publisher(String, '/lara/text_command', 10)
        self.reset()
        self.create_subscription(String, '/bt_status', self._bt, 10)
        self.create_subscription(String, '/plano_rejeitado', self._rej, 10)
        self.create_subscription(String, '/sim/speech', lambda m: self.speech.append(m.data), 10)

    def reset(self):
        self.mission_id = None
        self.done = None
        self.speech = []

    def _bt(self, msg):
        m = _STATUS_RE.match(msg.data)
        if not m:
            return
        status, mid = m.group(1), int(m.group(2))
        if status == 'STARTED':
            if self.mission_id is None:
                self.mission_id = mid
            return
        if mid == self.mission_id:
            self.done = f'{status} mission_id={mid}'

    def _rej(self, msg):
        if self.mission_id is None:
            self.done = 'REJECTED'


def spin_until(node, cond, deadline):
    while not cond() and time.time() < deadline:
        rclpy.spin_once(node, timeout_sec=0.5)


def main():
    cmds = [line.strip() for line in open(sys.argv[1])
            if line.strip() and not line.startswith('#')]
    timeout = float(sys.argv[2]) if len(sys.argv) > 2 else 300.0
    hard_cap = float(sys.argv[3]) if len(sys.argv) > 3 else max(timeout * 3, 900.0)
    rclpy.init()
    n = Driver()

    # Aguardar o mission_control subscrever /lara/text_command
    while n.count_subscribers('/lara/text_command') == 0:
        rclpy.spin_once(n, timeout_sec=1.0)
    time.sleep(2.0)

    results = []
    for c in cmds:
        n.reset()
        n.pub.publish(String(data=c))
        t0 = time.time()
        spin_until(n, lambda: n.done is not None, t0 + timeout)
        res = n.done
        if res is None:
            spin_until(n, lambda: n.done is not None, t0 + hard_cap)
            res = f'TIMEOUT->{n.done or "STUCK"}'
        dt = time.time() - t0
        spin_until(n, lambda: False, time.time() + 3.0)
        results.append((c, res, dt))
        print(f'[{res:>24}] {dt:6.1f}s  {c!r}  speech={n.speech}', flush=True)
        if res.endswith('STUCK'):
            print('Missão não terminou nem no hard cap; abortando a bateria.', flush=True)
            break
        time.sleep(2.0)

    ok = sum(1 for _, r, _ in results if r.startswith('SUCCESS'))
    print(f'TOTAL: {ok}/{len(results)} SUCCESS', flush=True)
    rclpy.shutdown()


if __name__ == '__main__':
    main()
