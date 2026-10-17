from collections import deque

from std_msgs.msg import String

from mission_control.skills.skill import Skill

SIM_TEXT_TOPIC = '/lara/text_command'


class SimTextHear(Skill):
    """Substitui ``Hear`` na simulação: o "ouvido" é o tópico ``/lara/text_command``.

    A assinatura só é criada na primeira execução, para não pendurar um
    subscriber em todas as missões. Comandos que chegam enquanto o robô
    executa outro ficam numa fila e são entregues em ordem.
    """

    def __init__(self, skills_manager):
        super().__init__(skills_manager=skills_manager)
        self._description = f"Waits for a text command on {SIM_TEXT_TOPIC} (simulation stand-in for Hear)"
        self.__queue: deque = deque()
        self.__heard_text: str = None
        self.__subscription = None

    @property
    def description(self) -> str:
        return self._description

    def _on_text(self, msg: String) -> None:
        text = (msg.data or '').strip()
        if text:
            self.__queue.append(text)
            self.get_logger().info(f'SimTextHear: comando enfileirado "{text}" (fila={len(self.__queue)})')

    def ensure_subscribed(self) -> None:
        if self.__subscription is None:
            self.__subscription = self.node.create_subscription(String, SIM_TEXT_TOPIC, self._on_text, 10)
            self.get_logger().info(f'SimTextHear: a ouvir {SIM_TEXT_TOPIC}')

    def execute(self, reset: bool, context: list[str] = None) -> bool:
        self.ensure_subscribed()
        if reset:
            self.__heard_text = None
        if not self.__queue:
            return False
        self.__heard_text = self.__queue.popleft()
        return True

    def is_ready(self) -> bool:
        return bool(self.__queue)

    def get_heard_text(self):
        return self.__heard_text
