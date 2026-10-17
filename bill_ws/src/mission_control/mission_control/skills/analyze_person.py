from mission_control.skills.skill import Skill
from bill_interfaces.srv import RecognizeDemographicsSrv
from threading import Lock

class AnalyzePerson(Skill):
    def __init__(self, skills_manager):
        super().__init__(skills_manager=skills_manager)
        self._description = "Analisa atributos demográficos da pessoa à frente"
        self.__done = True
        self.__lock_done = Lock()
        self.data = {}

    def _done_callback(self, future, request):
        try:
            response = future.result()
            self.data = {
                'race': response.race,
                'gender': response.gender,
                'age': response.age
            }
            with self.__lock_done:
                self.__done = True
            self.get_logger().info(f"Demografia capturada: {self.data}")
        except Exception as e:
            self.get_logger().error(f"Falha na análise demográfica: {e}")

    def execute(self, reset: bool) -> bool:
        if reset:
            with self.__lock_done:
                self.__done = False
            self.node.call_service_async('recognize_demographics', RecognizeDemographicsSrv.Request(), self._done_callback)

        with self.__lock_done:
            return self.__done