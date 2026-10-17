
from rosbags.rosbag2 import Reader
from rosbags.serde import deserialize_cdr

def calcular_art(bag_path):
    # Tópicos de interesse
    topic_nlp = '/nlp/whisper_transcription'
    topic_vision = '/vision/pose_estimations'
    topic_cmd_vel = '/cmd_vel'

    intent_timestamp = None
    intent_source = None
    intent_value = None

    print(f"--- Analisando Latência (ART) no bag: {bag_path} ---")

    with Reader(bag_path) as reader:
        for connection, timestamp, rawdata in reader.messages():
            
            # 1. Captura e Desserializa a entrada do intent (Voz)
            if connection.topic == topic_nlp:
                msg = deserialize_cdr(rawdata, connection.msgtype)
                # NOTA: Adaptado para capturar o atributo da mensagem.
                # Se o campo da sua custom msg ROS 2 for diferente, ajuste 'text' ou 'data'.
                intent_value = getattr(msg, 'text', getattr(msg, 'data', str(msg)))
                intent_timestamp = timestamp
                intent_source = "Voz"
                print(f"[{intent_source}] Intent detectado: '{intent_value}' no timestamp: {intent_timestamp}")

            # 2. Captura e Desserializa a entrada do intent (Visão)
            elif connection.topic == topic_vision:
                msg = deserialize_cdr(rawdata, connection.msgtype)
                # Seguindo o comportamento da classe MultimodalNavigation que acessa pose.name
                intent_value = getattr(msg, 'name', str(msg))
                intent_timestamp = timestamp
                intent_source = "Visão"
                print(f"[{intent_source}] Pose detectada: '{intent_value}' no timestamp: {intent_timestamp}")

            # 3. Captura a saída do motor e calcula a diferença
            elif connection.topic == topic_cmd_vel and intent_timestamp is not None:
                cmd_timestamp = timestamp
                delta_ms = (cmd_timestamp - intent_timestamp) / 1_000_000.0
                
                print(f"Resposta gerada no /cmd_vel no timestamp: {cmd_timestamp}")
                print(f"-> ART (Actuator Response Time): {delta_ms:.2f} ms\n")
                
                # Reseta para buscar o próximo comando no bag
                intent_timestamp = None

# Exemplo de uso:
# calcular_art('./art_latency_test')
