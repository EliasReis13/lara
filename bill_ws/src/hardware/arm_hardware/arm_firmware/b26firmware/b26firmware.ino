#include <Arduino.h>

#include "LX16A-bus.h"

const int JOINT_COUNT = 8;
const int MOTOR_COUNT = 10;

LX16A motors[MOTOR_COUNT] = {LX16A(0, Serial), LX16A(1, Serial), LX16A(2, Serial), LX16A(3, Serial), LX16A(4, Serial),
                             LX16A(5, Serial), LX16A(6, Serial), LX16A(7, Serial), LX16A(8, Serial), LX16A(9, Serial)};

char serial_buffer[256];
int buffer_pos = 0;
unsigned long last_status_time = 0;
const int STATUS_INTERVAL = 250;

void setup() {
  Serial.begin(115200);
  pinMode(2, OUTPUT);

  for (int i = 0; i < MOTOR_COUNT; i++) {
    motors[i].initialize();
    motors[i].enableTorque();
    motors[i].setServoMode();
  }

  // MOVER PARA HOME LEFT AO LIGAR NA TOMADA (Valores calculados para a Pose do MoveIt)
  motors[0].move(120.0, 1000);          // Elevador
  motors[1].move(190.0, 1000);          // Base (100.0 de offset + 90 graus)
  motors[2].move(106.0, 1000);          // Ombro (Mestre)
  motors[3].move(240.0 - 106.0, 1000);  // Ombro (Escravo - Invertido)
  motors[4].move(58.85, 1000);          // Cotovelo (Mestre)
  motors[5].move(240.0 - 58.85, 1000);  // Cotovelo (Escravo - Invertido)
  motors[6].move(112.0, 1000);          // Cotovelo Pan
  motors[7].move(28.0, 1000);           // Pulso Tilt
  motors[8].move(140.0, 1000);          // Pulso Pan
  motors[9].move(35.0, 1000);           // Garra

  delay(1800);  // Dá tempo para o movimento completar
}

void loop() {
  // Se o PC enviou algo, processa
  if (Serial.available() > 0) {
    processar_comandos_serial();
  }

  // Publica o estado apenas no intervalo definido
  unsigned long current_time = millis();
  if (current_time - last_status_time >= STATUS_INTERVAL) {
    last_status_time = current_time;
    publicar_estado_atual();
  }
}

void processar_comandos_serial() {
  while (Serial.available() > 0) {
    char in_char = Serial.read();
    if (in_char == '\n') {
      serial_buffer[buffer_pos] = '\0';
      char* comando_p = strchr(serial_buffer, 'P');
      if (comando_p != NULL) {
        float p[JOINT_COUNT];
        int extraidos = sscanf(comando_p + 2, "%f %f %f %f %f %f %f %f", &p[0], &p[1], &p[2], &p[3], &p[4], &p[5], &p[6], &p[7]);
        if (extraidos == JOINT_COUNT) {
          digitalWrite(2, !digitalRead(2));
          motors[0].move(p[0], 100);
          motors[1].move(p[1], 100);
          motors[2].move(p[2], 100);
          motors[3].move(240.0 - p[2], 100);
          motors[4].move(p[3], 100);
          motors[5].move(240.0 - p[3] - 15.0, 100);
          motors[6].move(p[4], 100);
          motors[7].move(p[5], 100);
          motors[8].move(p[6], 100);
          motors[9].move(p[7], 100);
        }
      }
      buffer_pos = 0;
    } else if (buffer_pos < sizeof(serial_buffer) - 1) {
      serial_buffer[buffer_pos++] = in_char;
    }
  }
}
void publicar_estado_atual() {
  float temp_angles[JOINT_COUNT];

  // Lê todos os motores
  for (int i = 0; i < JOINT_COUNT; i++) {
    int m_idx = (i < 3) ? i : (i == 3 ? 4 : i + 2);
    temp_angles[i] = motors[m_idx].getPhysicalAngle();
  }

  // Só envia se o barramento estiver livre
  Serial.print("S ");
  for (int i = 0; i < JOINT_COUNT; i++) {
    Serial.print(temp_angles[i]);
    if (i < JOINT_COUNT - 1) Serial.print(" ");
  }
  Serial.println();
}