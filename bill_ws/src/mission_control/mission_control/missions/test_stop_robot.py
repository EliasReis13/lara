from enum import Enum, auto
from mission_control.missions.mission import Mission

class TestStopRobot(Mission):
    """
    Missão dedicada exclusivamente para testar a função stop_robot().
    O robô inicia um deslocamento usando o Nav2 e, após alguns segundos,
    o cancelamento é forçado para validar a parada inercial.
    """

    class Steps(Enum):
        INIT = auto()
        MOVING = auto()
        HALTING = auto()
        DONE = auto()

    @property
    def required_services(self) -> list[str]:
        return ['go_to_location', 'speak']

    def __init__(self, logger, node):
        super().__init__(logger=logger, node=node)
        self.current_step = self.Steps.INIT
        
        # O MissionControlNode roda a 1000Hz (1000 ticks por segundo)
        self.move_ticks = 0
        self.TICKS_TO_WAIT = 5000  # Tempo de espera (5 segundos) para o robô ganhar velocidade

    def execute(self):
        match self.current_step:
            case self.Steps.INIT:
                self.logger.info("Iniciando missão de teste de parada...")
                self.skills_manager.execute_sub_skill('Speak', reset=True, text='Testing emergency stop')
                self.current_step = self.Steps.MOVING

            case self.Steps.MOVING:
                # Inicia a navegação para um ponto já mapeado
                # O reset_action é True apenas no primeiro tick (quando move_ticks == 0)
                self.skills_manager.execute_sub_skill('GoToLocation', reset=(self.move_ticks == 0), location_name='entrance_door')
                
                self.move_ticks += 1
                
                # Após 5 segundos, interrompe tudo
                if self.move_ticks >= self.TICKS_TO_WAIT:
                    self.logger.warn("Tempo de movimento esgotado. Disparando stop_robot()!")
                    self.current_step = self.Steps.HALTING

            case self.Steps.HALTING:
                # Aciona diretamente a função do nó principal que cancela o Nav2 e envia cmd_vel zerado
                self.node.stop_robot()
                
                # Feedback auditivo da conclusão
                self.skills_manager.execute_sub_skill('Speak', reset=True, text='Stop command executed')
                self.logger.info("Missão de teste concluída. Verifique no simulador se os motores pararam fisicamente.")
                self.current_step = self.Steps.DONE

            case self.Steps.DONE:
                # Mantém o estado final ocioso
                pass