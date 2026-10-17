import math
import time

import serial

# Configuracoes da Interface de Hardware
SERIAL_PORT = "/dev/ttyUSB0"
BAUD_RATE = 115200
TICKS_PER_REV = 375.0

try:
    # Abre a conexao serial
    ser = serial.Serial(SERIAL_PORT, BAUD_RATE, timeout=1.0)
    time.sleep(2)  # Aguarda o reset do Arduino
    print("Conexão serial estabelecida com bill_control.ino")
except Exception as e:
    print(f"Erro ao abrir a porta serial: {e}")
    exit()


def send_pwm(pwm):
    """Envia o comando de PWM para os 4 motores"""
    cmd = f"m {pwm} {pwm} {pwm} {pwm}\n"
    ser.write(cmd.encode("utf-8"))


def read_encoders():
    """Solicita e le o estado dos encoders"""
    ser.write(b"e\n")
    line = ser.readline().decode("utf-8").strip()
    parts = line.split()

    # Valida se a string recebida esta no formato correto:
    # "e <TICK_FL> <TICK_FR> <TICK_RL> <TICK_RR> <MICROS>"
    if len(parts) == 6 and parts[0] == "e":
        ticks = [int(parts[1]), int(parts[2]), int(parts[3]), int(parts[4])]
        micros = int(parts[5])
        return ticks, micros
    return None, None


# Para o robô por seguranca antes de iniciar
send_pwm(0)

print("\n--- Modo de Calibração ---")
print("Coloque o robô no chão para considerar o atrito real.")

while True:
    try:
        val = input("\nDigite o PWM (0 a 255) ou 'q' para sair: ")
        if val.lower() == "q":
            break

        pwm_cmd = int(val)

        # 1. Aciona os motores
        send_pwm(pwm_cmd)
        time.sleep(1.0)  # Aguarda 1 segundo para a velocidade estabilizar

        # 2. Coleta a primeira amostra
        ticks1, time1 = read_encoders()
        time.sleep(0.5)  # Tempo de medicao (delta T)

        # 3. Coleta a segunda amostra
        ticks2, time2 = read_encoders()

        # 4. Para o robô imediatamente
        send_pwm(0)

        # 5. Calcula as velocidades
        if ticks1 and ticks2:
            dt_seconds = (time2 - time1) / 1000000.0

            if dt_seconds > 0:
                rads_s = []
                for i in range(4):
                    delta_ticks = ticks2[i] - ticks1[i]
                    rads = (delta_ticks / TICKS_PER_REV) * 2 * math.pi
                    rads_s.append(rads / dt_seconds)

                media_rads = sum(rads_s) / 4.0

                print(f"\nResultados para PWM = {pwm_cmd} com dt = {dt_seconds:.3f}s:")
                print(f"FL: {rads_s[0]:.2f} rad/s | FR: {rads_s[1]:.2f} rad/s")
                print(f"RL: {rads_s[2]:.2f} rad/s | RR: {rads_s[3]:.2f} rad/s")
                print(f"Média do robô: {media_rads:.2f} rad/s")
            else:
                print("Erro de leitura de tempo do Arduino.")
        else:
            print("Falha ao ler os encoders.")

    except KeyboardInterrupt:
        break
    except ValueError:
        print("Entrada inválida. Digite um número inteiro.")

send_pwm(0)
ser.close()
print("\nConexão encerrada.")
