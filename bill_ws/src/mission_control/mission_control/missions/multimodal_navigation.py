from enum import Enum, auto

from geometry_msgs.msg import PoseStamped

from mission_control.generate_pdf.save_pdf import SavePDF
from mission_control.missions.mission import Mission
from mission_control.pose import BoundingBox


class MultimodalNavigation(Mission):
    """
    Máquina de estados para Navegação Multimodal.
    Processa concorrentemente entradas de voz (Whisper) e visão (Gestos),
    resolve conflitos hierárquicos e delega ações de cinemática e navegação.

    Arquitetura de canais independentes:
      - Cada canal sensorial (voz / visão) mantém seu próprio estado
        (_voice_pending, _vision_pending) e é re-disparado individualmente
        assim que o resultado anterior é consumido.
      - A fusão ocorre dentro de uma janela temporal configurável
        (FUSION_WINDOW_NS) para correlacionar entradas próximas no tempo.
    """

    # ------------------------------------------------------------------ #
    #  Janela de fusão: tempo máximo (ns) entre as duas leituras para
    #  que sejam consideradas "simultâneas" na resolução de conflitos.
    # ------------------------------------------------------------------ #
    FUSION_WINDOW_NS = 20_000_000_000  # 10 s

    class Steps(Enum):
        INIT = auto()  # Inicialização dos sensores
        MULTIMODAL_LOOP = auto()  # Laço principal não-bloqueante (escuta e vê)

    @property
    def required_services(self) -> list[str]:
        return ["hear", "speak", "recognize_pose", "go_to_location", "recognize_object_position", "go_to_person", "follow_person"]

    def __init__(self, logger, node):
        super().__init__(logger=logger, node=node)
        self.current_step = self.Steps.INIT

        self.pdf_saver = SavePDF(mission_name="multimodal_navigation")

        # Variáveis de estado para rastrear ações de navegação em andamento
        self.action_in_progress = None
        self.last_action = None

        self.last_person_pose = None
        self.target_pose = None
        self.current_operator_bbox = None

        # ------------------------------------------------------------ #
        #  Estado independente por canal sensorial
        # ------------------------------------------------------------ #
        #  _voice_pending / _vision_pending: True enquanto a chamada
        #  assíncrona do respectivo serviço ainda não retornou.
        # ------------------------------------------------------------ #
        self._voice_pending: bool = False
        self._vision_pending: bool = False
        self._hear_is_contaminated: bool = False
        self._voice_cooldown_until: float = 0.0

        # Flag de parada síncrona: garante que o ciclo de follow não
        # re-envie goals após um stop ser detectado no mesmo tick.
        self._stop_requested: bool = False

        # Contexto para o Whisper — palavras-chave configuráveis via launch (parâmetro voice_context)
        self.VOICE_CONTEXT: list[str] = list(self.node.get_parameter("voice_context").value)

        # Últimos resultados brutos (texto / pose) — acumulados entre ticks
        self._last_voice_text: str | None = None
        self._last_gesture_pose = None  # Pose object

        # Timestamps (nanosegundos) de quando cada resultado chegou
        self._voice_result_time: int = 0
        self._vision_result_time: int = 0

    # ================================================================ #
    #  Mapeamento de intenções                                          #
    # ================================================================ #

    def map_voice(self, text: str) -> str:
        """
        Analisa o texto transcrito pelo Whisper e mapeia para uma intenção (Intent).
        """
        if not text:
            return None
        t = text.lower()

        if "stop" in t:
            return "pare"
        if "follow" in t:
            return "me_siga"
        if "living" in t:
            return "sala"
        if "bedroom" in t:
            return "quarto"
        if "kitchen" in t:
            return "cozinha"
        if "here" in t:
            return "venha_mim"
        return None

    def map_gesture(self, pose) -> str:
        """
        Analisa a classe da pose/gesto detectada pela Câmera e mapeia para a intenção padronizada (Intent).
        """
        if not pose or not pose.name:
            return None
        n = pose.name.lower()

        if "stop" in n:
            return "pare"
        if "follow" in n:
            return "me_siga"
        if "living" in n:
            return "sala"
        if "bedroom" in n:
            return "quarto"
        if "kitchen" in n:
            return "cozinha"
        if "here" in n:
            return "venha_mim"
        return None

    def _speak(self, text: str, reset: bool = True) -> bool:
        """
        Garante que qualquer chamada de voz (Speak) marque imediatamente
        a gravação atual como contaminada e aplique cooldown pós-fala.
        """
        now_sec = self.node.get_clock().now().nanoseconds / 1e9
        self._voice_cooldown_until = now_sec + 1.5
        if self._voice_pending:
            self._hear_is_contaminated = True
        return self.skills_manager.execute_sub_skill("Speak", reset=reset, text=text)

    # ================================================================ #
    #  Tratamento de intenção                                           #
    # ================================================================ #

    def handle_intent(self, intent: str, latency_start_time: int):
        """
        Toma a decisão baseada na intenção validada e registra o tempo para extração de métricas.
        """
        decision_time = self.node.get_clock().now().nanoseconds
        latency_ms = (decision_time - latency_start_time) / 1e6

        self.logger.info(f"\033[92m[Multimodal] Intent recebida: {intent} | Latência de fusão: {latency_ms:.2f} ms\033[0m")

        if intent == "pare":
            # Parada imediata: envia /cmd_vel zerado e cancela o Nav2
            self.node.stop_robot()
            self.action_in_progress = None
            self.last_action = None
            self._stop_requested = True
            self.logger.info("Ação PARE executada. Robô parado.")
            self._speak(f"Intent received: {intent}. Action STOP executed. Robot stopped.")

        else:
            if self.current_step == self.Steps.MULTIMODAL_LOOP:
                if self.action_in_progress and self.action_in_progress.startswith("me_siga"):
                    self.logger.info(f"Ignorando intent '{intent}' pois o robô está em modo 'me_siga'. Só parará com pose/voz de stop.")
                    self._speak(f"Ignoring intent {intent} because I am in follow mode. I will only stop with a stop pose or voice command.")
                else:
                    self.action_in_progress = intent
                    self._speak(f"Intent received: {intent}. I will now execute the action: {intent}")

    # ================================================================ #
    #  Execução contínua da ação de navegação                           #
    # ================================================================ #

    def execute_current_action(self):
        """
        Executa a ação contínua de navegação.
        """
        # Guarda síncrona: se um stop foi requisitado (via handle_intent
        # ou verificação contínua), não executa nenhuma ação neste tick
        # para evitar re-envio de goals ao Nav2.
        if self._stop_requested:
            self._stop_requested = False
            self.action_in_progress = None
            self.last_action = None
            return

        if not self.action_in_progress:
            self.last_action = None
            return

        # Segurança absoluta contínua para o follow me
        if self.action_in_progress.startswith("me_siga") and self.last_person_pose:
            pose_name = self.last_person_pose.name.lower() if self.last_person_pose.name else ""
            if "stop" in pose_name or "pare" in pose_name:
                self.node.stop_robot()
                self.action_in_progress = None
                self.last_action = None
                self._stop_requested = True
                self.logger.info("Ação PARE executada via verificação contínua. Robô parou de seguir.")
                self._speak("Stop action executed. Robot stopped following.")
                return

        # Verifica se a intenção atual é nova para aplicar reset=True no serviço
        reset_action = self.action_in_progress != self.last_action
        self.last_action = self.action_in_progress

        if self.action_in_progress == "sala":
            done = self.skills_manager.execute_sub_skill("GoToLocation", reset=reset_action, location_name="living_room")
        elif self.action_in_progress == "quarto":
            done = self.skills_manager.execute_sub_skill("GoToLocation", reset=reset_action, location_name="bedroom")
        elif self.action_in_progress == "cozinha":
            done = self.skills_manager.execute_sub_skill("GoToLocation", reset=reset_action, location_name="kitchen")

        elif self.action_in_progress == "venha_mim":
            if not self.last_person_pose:
                self.logger.warn("Ação venha_mim requisitada mas nenhuma pose foi detectada.")
                done = True
            else:
                bbox = BoundingBox(x1=int(self.last_person_pose.x1), y1=int(self.last_person_pose.y1), x2=int(self.last_person_pose.x2), y2=int(self.last_person_pose.y2), name="operator")
                done_recognition = self.skills_manager.execute_sub_skill("RecognizeObjectPosition", reset=reset_action, bboxes=[bbox])
                if done_recognition:
                    positions = self.skills_manager.get_skill_object("RecognizeObjectPosition").get_recognized_object_positions()
                    if positions and (positions[0].x != 0 or positions[0].y != 0 or positions[0].z != 0):
                        pos = positions[0]
                        self.target_pose = PoseStamped()
                        self.target_pose.header.frame_id = "base_footprint"
                        self.target_pose.header.stamp = self.node.get_clock().now().to_msg()
                        self.target_pose.pose.position.x = float(pos.x)
                        self.target_pose.pose.position.y = -float(pos.y)
                        self.target_pose.pose.position.z = 0.0
                        self.target_pose.pose.orientation.w = 1.0

                        self.action_in_progress = "venha_mim_go_to_person"
                        done = False
                    else:
                        self.logger.warn("Posição 3D inválida para a pessoa.")
                        done = True
                else:
                    done = False

        elif self.action_in_progress == "venha_mim_go_to_person":
            done = self.skills_manager.execute_sub_skill("GoToPerson", reset=reset_action, target_pose=self.target_pose)

        elif self.action_in_progress == "me_siga":
            pose = self.last_person_pose
            if not pose:
                done = False
            elif pose.name and ("stop" in pose.name.lower() or "pare" in pose.name.lower()):
                self.node.stop_robot()
                self.action_in_progress = None
                self.last_action = None
                self._stop_requested = True
                self.logger.info("Ação PARE executada. Robô parou de seguir.")
                self._speak("Stop action executed. Robot stopped following.")
                done = True
            else:
                if pose.name in ["unknown"]:
                    self.logger.info(f"[Multimodal] Pessoa detectada, mas identidade/ação desconhecida: {pose.name}")

                if pose.name == "no detections":
                    self.logger.info("[Multimodal] Nenhuma pessoa detectada.")
                    self.action_in_progress = "me_siga_call_operator"
                    done = False
                elif pose.x1 == 0 and pose.y1 == 0 and pose.x2 == 0 and pose.y2 == 0:
                    self.logger.warn("[Multimodal] Recebido BBOX zerado (0,0,0,0) — ignorando frame.")
                    done = False
                else:
                    self.current_operator_bbox = BoundingBox(x1=int(pose.x1), y1=int(pose.y1), x2=int(pose.x2), y2=int(pose.y2), name="operator")
                    self.action_in_progress = "me_siga_recognize_position"
                    done = False

        elif self.action_in_progress == "me_siga_recognize_position":
            done_recognition = self.skills_manager.execute_sub_skill("RecognizeObjectPosition", reset=reset_action, bboxes=[self.current_operator_bbox])
            if done_recognition:
                positions = self.skills_manager.get_skill_object("RecognizeObjectPosition").get_recognized_object_positions()

                if not positions:
                    self.logger.warn("[Multimodal] Lista de posições vazia.")
                    self.action_in_progress = "me_siga"
                    done = False
                else:
                    pos = positions[0]

                    if pos.x == 0 and pos.y == 0 and pos.z == 0:
                        self.logger.warn("Posição 3D inválida (0, 0, 0)...")
                        self.action_in_progress = "me_siga"
                        done = False
                    else:
                        self.target_pose = PoseStamped()
                        self.target_pose.header.frame_id = "base_footprint"
                        self.target_pose.header.stamp = self.node.get_clock().now().to_msg()
                        self.target_pose.pose.position.x = float(pos.x)
                        self.target_pose.pose.position.y = -float(pos.y)
                        self.target_pose.pose.position.z = 0.0
                        self.target_pose.pose.orientation.w = 1.0

                        self.action_in_progress = "me_siga_follow_person"
                        done = False
            else:
                done = False

        elif self.action_in_progress == "me_siga_follow_person":
            done_follow = self.skills_manager.execute_sub_skill("FollowPerson", reset=reset_action, target_pose=self.target_pose)
            if done_follow:
                self.action_in_progress = "me_siga"
            done = False

        elif self.action_in_progress == "me_siga_call_operator":
            if self._speak("I can not see you, please look at me", reset=reset_action):
                self.action_in_progress = "me_siga"
            done = False
        else:
            done = True

        # Se a ação foi finalizada (ex: robô chegou no destino), zera a intenção atual
        if done:
            self.logger.info(f"Ação {self.action_in_progress} concluída.")
            self._speak(f"Action {self.action_in_progress} completed.")
            self.action_in_progress = None
            self.last_action = None

    # ================================================================ #
    #  Canais sensoriais independentes                                  #
    # ================================================================ #

    def _poll_voice(self) -> str | None:
        """
        Verifica o canal de voz de forma não-bloqueante.
        Retorna a intent mapeada se houver resultado novo, ou None.
        Re-dispara o serviço Hear assim que o resultado é consumido.
        Garante que o robô não escute a si mesmo enquanto fala.
        """
        now_sec = self.node.get_clock().now().nanoseconds / 1e9

        # Se a skill Speak estiver em execução no momento:
        if not self.skills_manager.is_ready("Speak"):
            self._voice_cooldown_until = now_sec + 2.0  # aplica cooldown enquanto e logo após falar
            if self._voice_pending:
                self._hear_is_contaminated = True  # marca que a gravação paralela foi contaminada
            return None

        # Se estiver em período de cooldown (esperando 2.0s após o Speak terminar):
        if now_sec < self._voice_cooldown_until:
            return None

        if not self._voice_pending:
            # Nenhuma requisição em andamento — dispara uma nova escuta limpa
            self._voice_pending = True
            self._hear_is_contaminated = False
            self.skills_manager.execute_sub_skill("Hear", reset=True, context=self.VOICE_CONTEXT)
            return None

        # Requisição em andamento — verifica se já terminou
        if not self.skills_manager.is_ready("Hear"):
            return None  # ainda processando — não bloqueia

        # Resultado disponível
        self._voice_pending = False
        self._voice_result_time = self.node.get_clock().now().nanoseconds

        hear_skill = self.skills_manager.get_skill_object("Hear")
        text = hear_skill.get_heard_text()

        # Verifica se o áudio foi contaminado (gravado enquanto o robô falava)
        is_contaminated = self._hear_is_contaminated
        if self._hear_is_contaminated:
            self.logger.info("\033[93m[Voz] Áudio capturado enquanto o robô falava (provavelmente contaminado).\033[0m")
            self._hear_is_contaminated = False
            self._voice_cooldown_until = now_sec + 0.5

        # salvar no pdf os dados e retornar intent
        if text:
            db_max = hear_skill.get_db_max()
            db_mean = hear_skill.get_db_mean()
            intent = self.map_voice(text)

            self.logger.info(f"\033[96m[Voz] Ouvido: '{text}' | Intent: '{intent}' | Noise Max: {db_max:.1f} dBFS | Mean: {db_mean:.1f} dBFS\033[0m")
            self._last_voice_text = text

            # Adiciona nota de contaminação se for o caso
            pdf_text = f"{text} (PROVAVELMENTE CONTAMINADO)" if is_contaminated else text

            # Salva o log (JSON e PDF) em pdf_logs/multimodal_navigation
            self.pdf_saver.add_multimodal_audio(
                whisper_text=pdf_text,
                intent=intent if intent else "None",
                db_mean=db_mean,
                db_max=db_max,
            )
            self.pdf_saver.generate_pdf()

            return intent

        # Sem texto útil — re-dispara imediatamente
        self._voice_pending = True
        self.skills_manager.execute_sub_skill("Hear", reset=True, context=self.VOICE_CONTEXT)
        return None

    def _poll_vision(self) -> str | None:
        """
        Verifica o canal de visão de forma não-bloqueante.
        Retorna a intent mapeada se houver resultado novo, ou None.
        Re-dispara o serviço RecognizePose assim que o resultado é consumido.
        """
        if not self._vision_pending:
            self._vision_pending = True
            self.skills_manager.execute_sub_skill("RecognizePose", reset=True)
            return None

        if not self.skills_manager.is_ready("RecognizePose"):
            return None

        # Resultado disponível
        self._vision_pending = False
        self._vision_result_time = self.node.get_clock().now().nanoseconds

        pose = self.skills_manager.get_skill_object("RecognizePose").get_recognized_pose()
        if pose and pose.name:
            pose_lower = pose.name.lower()

            if pose_lower not in ["unknown", "n/a"]:
                self._last_gesture_pose = pose

            # Atualiza a posição (bbox) da pessoa sempre que uma pessoa é
            # detectada — inclusive para 'unknown' e 'nao_acao'. A bbox é
            # válida mesmo quando o gesto é indeterminado. Essencial para o
            # follow contínuo não operar com posições desatualizadas.
            if pose_lower not in ["no detections", "n/a"]:
                self.last_person_pose = pose

            if pose_lower not in ["unknown", "n/a", "nao_acao"]:
                self.logger.info(f"\033[93m[Gesto] Visto: {pose.name}\033[0m")

            if pose_lower not in ["unknown", "n/a", "no detections", "nao_acao"]:
                intent = self.map_gesture(pose)

                # Re-dispara a visão imediatamente
                self._vision_pending = True
                self.skills_manager.execute_sub_skill("RecognizePose", reset=True)

                return intent

        # Pose inválida — re-dispara
        self._vision_pending = True
        self.skills_manager.execute_sub_skill("RecognizePose", reset=True)
        return None

    # ================================================================ #
    #  Fusão sensorial                                                  #
    # ================================================================ #

    def _fuse_intents(self, voice_intent: str | None, gesture_intent: str | None) -> tuple[str | None, int]:
        """
        Aplica a hierarquia de resolução de conflitos e retorna
        (intent_final, latency_start_time).

        Regras de fusão:
          1. Segurança Absoluta — 'pare' de qualquer canal tem prioridade máxima.
          2. Co-dependência — 'me_siga' por voz requer confirmação visual futura.
          3. Navegação Padrão — gesto tem prioridade sobre voz.

        Janela temporal:
          Se ambos os resultados chegaram dentro de FUSION_WINDOW_NS,
          a fusão os trata como simultâneos.  Caso contrário, apenas
          o canal mais recente é considerado.
        """
        if not voice_intent and not gesture_intent:
            return None, 0

        # Timestamp de referência para cálculo de latência
        latency_start = max(self._voice_result_time, self._vision_result_time)

        # Verifica se os resultados estão dentro da janela de fusão
        time_diff = abs(self._voice_result_time - self._vision_result_time)
        both_in_window = voice_intent and gesture_intent and time_diff <= self.FUSION_WINDOW_NS

        # ---- Hierarquia 1: Segurança Absoluta ----
        if gesture_intent == "pare" or voice_intent == "pare":
            return "pare", latency_start

        # ---- Hierarquia 2: Co-dependência de "me_siga" ----
        if voice_intent == "me_siga":
            self._speak("Please, step in front of me")
            return "me_siga", latency_start

        # ---- Hierarquia 3: Fusão dentro da janela temporal ----
        if both_in_window:
            # Gesto tem prioridade quando há ambiguidade
            intent = gesture_intent if gesture_intent else voice_intent
            return intent, latency_start

        # ---- Fora da janela: considera apenas o mais recente ----
        if voice_intent and gesture_intent:
            if self._voice_result_time >= self._vision_result_time:
                return voice_intent, self._voice_result_time
            else:
                return gesture_intent, self._vision_result_time

        # Apenas um canal produziu resultado
        intent = gesture_intent if gesture_intent else voice_intent
        return intent, latency_start

    # ================================================================ #
    #  Loop principal                                                   #
    # ================================================================ #

    def execute(self):
        """
        Loop principal chamado periodicamente pelo nó do Mission Control.

        Cada tick:
          1. Consulta os dois canais sensoriais de forma não-bloqueante.
          2. Funde as intenções com resolução de conflitos.
          3. Despacha/executa a ação de navegação resultante.
        """
        match self.current_step:
            case self.Steps.INIT:
                self.logger.info("Iniciando Multimodal Navigation...")
                self._speak("Inicializing multimodal navigation")

                # Transição — os canais serão disparados no primeiro tick do MULTIMODAL_LOOP
                self.current_step = self.Steps.MULTIMODAL_LOOP

            case self.Steps.MULTIMODAL_LOOP:
                # 1. Poll independente dos dois canais sensoriais
                voice_intent = self._poll_voice()
                gesture_intent = self._poll_vision()

                # 2. Fusão sensorial com resolução de conflitos
                intent, latency_start = self._fuse_intents(voice_intent, gesture_intent)

                # 3. Trata a intenção fundida neste tick
                if intent:
                    self.handle_intent(intent, latency_start_time=latency_start)

                # 4. Mantém a ação de navegação rodando
                self.execute_current_action()
