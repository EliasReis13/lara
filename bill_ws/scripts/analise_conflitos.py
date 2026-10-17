
from rosbags.rosbag2 import Reader
from rosbags.serde import deserialize_cdr

def analisar_conflitos(bag_path):
    topic_nlp = '/nlp/whisper_transcription'
    topic_vision = '/vision/pose_estimations'
    topic_cmd_vel = '/cmd_vel'

    # Janela de fusão definida na classe MultimodalNavigation (500 ms)
    fusion_window_ns = 500_000_000 
    
    last_voice_ts = 0
    last_vision_ts = 0
    last_voice_intent = ""
    last_vision_intent = ""
    
    conflict_detected = False
    conflict_ts = 0

    print(f"--- Analisando Resolução de Conflitos no bag: {bag_path} ---")

    with Reader(bag_path) as reader:
        for connection, timestamp, rawdata in reader.messages():
            
            # 1. Monitoramento de Entradas Assíncronas (com desserialização)
            if connection.topic == topic_nlp:
                msg = deserialize_cdr(rawdata, connection.msgtype)
                last_voice_intent = getattr(msg, 'text', getattr(msg, 'data', str(msg)))
                last_voice_ts = timestamp
                
            elif connection.topic == topic_vision:
                msg = deserialize_cdr(rawdata, connection.msgtype)
                last_vision_intent = getattr(msg, 'name', str(msg))
                last_vision_ts = timestamp

            # 2. Detecção de Conflito na Fusion Window
            if not conflict_detected and last_voice_ts > 0 and last_vision_ts > 0:
                if abs(last_voice_ts - last_vision_ts) <= fusion_window_ns:
                    conflict_detected = True
                    # Conforme o método _fuse_intents, o tempo de latência inicia no tempo máximo entre as duas leituras
                    conflict_ts = max(last_voice_ts, last_vision_ts) 
                    print(f"\n[ALERTA] Conflito detectado na Fusion Window!")
                    print(f"Voz: '{last_voice_intent}' | Visão: '{last_vision_intent}'")
                    print(f"Timestamp do conflito (referência de fusão): {conflict_ts}")

            # 3. Verificação da Hierarquia de Segurança (Stop Absoluto)
            elif connection.topic == topic_cmd_vel and conflict_detected:
                msg = deserialize_cdr(rawdata, connection.msgtype)
                
                # Verifica se o comando é um STOP absoluto (todas velocidades zero)
                if msg.linear.x == 0.0 and msg.angular.z == 0.0:
                    stop_ts = timestamp
                    cancel_time_ms = (stop_ts - conflict_ts) / 1_000_000.0
                    
                    print(f"Comando de STOP (Prioridade) executado com sucesso no cmd_vel.")
                    print(f"-> Tempo até Cancelamento/Parada: {cancel_time_ms:.2f} ms")
                    
                    # Reseta o estado para avaliar o próximo conflito
                    conflict_detected = False
                    last_voice_ts = 0
                    last_vision_ts = 0
                    last_voice_intent = ""
                    last_vision_intent = ""

# Exemplo de uso:
# analisar_conflitos('./multimodal_test_20260728_103000')
