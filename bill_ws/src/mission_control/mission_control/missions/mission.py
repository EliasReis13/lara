from abc import ABC, abstractmethod
from mission_control.skills_manager import SkillsManager

class Mission(ABC):
    def __init__(self, logger, node):
        self.logger = logger 
        self.get_logger = lambda: self.logger 
        self.node = node
        self.skills_manager = SkillsManager(logger=logger, node=node)

    @property
    @abstractmethod
    def required_services(self) -> list[str]:
        """Uma lista de nomes de serviços que esta missão requer."""
        pass

    @abstractmethod
    def execute(self):
        raise NotImplementedError()