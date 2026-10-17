/*
   FIRMWARE DE NAVEGAÇÃO - BILL B26FE (ROS 2 JAZZY COMPATIBLE)
   Arquitetura: Interface Serial para ros2_control (PC-Centric)
   Controle: PID de velocidade por roda com filtro para encoders de baixa resolução

   Protocolo Serial (ASCII):
   - Enviar comando de velocidade: "v <RAD_S_FL> <RAD_S_FR> <RAD_S_RL> <RAD_S_RR>\n"
   - Enviar comando PWM direto:   "m <PWM_FL> <PWM_FR> <PWM_RL> <PWM_RR>\n" (fallback, -255 a 255)
   - Pedir leitura de encoders:   "e\n"
   - Resposta:                    "e <TICK_FL> <TICK_FR> <TICK_RL> <TICK_RR> <DELTA_TIME_MICROS>"
   - Ajustar PID em tempo real:   "p <Kp> <Ki> <Kd>\n"
*/

// --- 1. DEFINIÇÃO DE PINOS ---

// Motor Front Left (FL)
const int PIN_FL_EN = 25;   // PWM
const int PIN_FL_IN1 = 26;  // Direção
const int PIN_FL_IN2 = 27;
const int PIN_FL_ENC_A = 33;  // Interrupt
const int PIN_FL_ENC_B = 32;

// Motor Front Right (FR)
const int PIN_FR_EN = 21;   // PWM
const int PIN_FR_IN1 = 19;  // Direção
const int PIN_FR_IN2 = 18;
const int PIN_FR_ENC_A = 23;  // Interrupt
const int PIN_FR_ENC_B = 22;

const bool INV_MOTOR_FL = false;  // correto — não inverter
const bool INV_MOTOR_FR = false;  // correto — não inverter
const bool INV_MOTOR_RL = false;  // correto — não inverter
const bool INV_MOTOR_RR = false;  // correto — não inverter

const bool INV_ENC_FL = false;
const bool INV_ENC_FR = false;
const bool INV_ENC_RL = false;
const bool INV_ENC_RR = false;

// Motor Rear Left (RL)
const int PIN_RL_EN = 16;     // PWM 16
const int PIN_RL_IN1 = 4;     // Direção 4
const int PIN_RL_IN2 = 2;     // 2
const int PIN_RL_ENC_A = 5;   // Interrupt — trocado com RR (encoder físico da RL estava nos pinos da RR)
const int PIN_RL_ENC_B = 17;  // trocado com RR

// Motor Rear Right (RR)
const int PIN_RR_EN = 14;   // PWM
const int PIN_RR_IN1 = 13;  // Direção
const int PIN_RR_IN2 = 15;
const int PIN_RR_ENC_A = 35;  // Interrupt — trocado com RL (encoder físico da RR estava nos pinos da RL)
const int PIN_RR_ENC_B = 34;  // trocado com RL

// Outros
#define LED_STATUS 12

// --- 2. CONSTANTES E PARÂMETROS ---

// Encoder
const float TICKS_PER_REV_FRONT = 375.0;          // Ticks por revolução — rodas dianteiras
const float TICKS_PER_REV_REAR = 375.0;           // Ticks por revolução — rodas traseiras (ajustar se gear ratio diferente)
const float TICKS_PER_REV = TICKS_PER_REV_FRONT;  // Alias de compatibilidade
const float RAD_PER_TICK_FRONT = (2.0 * PI) / TICKS_PER_REV_FRONT;
const float RAD_PER_TICK_REAR = (2.0 * PI) / TICKS_PER_REV_REAR;
const float RAD_PER_TICK = RAD_PER_TICK_FRONT;  // Alias de compatibilidade

// PID - Ganhos (ajustados para encoders de baixa resolução)
// Com 375 ticks/rev, a medição de velocidade é ruidosa.
// Estratégia: PI puro (sem D) + filtro forte = movimento suave.
float Kp = 12.0;  // Proporcional — resposta inicial ao erro
float Ki = 18.0;  // Integral — elimina erro em regime permanente
float Kd = 0.0;   // Derivativo DESLIGADO — amplifica ruído do encoder

// Limites do PID
const float MAX_INTEGRAL = 150.0;  // Anti-windup
const int MIN_PWM = 40;            // PWM mínimo para vencer fricção estática
const int MAX_PWM = 255;

// Frequência do loop PID
// 20Hz (50ms) — acumula ~2-3 ticks por ciclo mesmo em baixa velocidade
// Menos ruidoso que 30Hz, ainda responsivo o suficiente
const unsigned long PID_INTERVAL_US = 50000;  // 50ms = 20Hz

// Filtro de velocidade (média exponencial)
// alpha mais baixo = mais suavização (menos tremor)
// 0.25 suaviza bem o ruído sem atrasar demais a resposta
const float VELOCITY_FILTER_ALPHA = 0.25;

// --- 3. VARIÁVEIS GLOBAIS ---

// Contadores de Encoder (Volatile para interrupções)
volatile long pos_fl = 0;
volatile long pos_fr = 0;
volatile long pos_rl = 0;
volatile long pos_rr = 0;

// Estado PID por roda (FL, FR, RL, RR)
struct WheelPID {
  float target_vel;    // Velocidade alvo (rad/s)
  long last_ticks;     // Ticks na última leitura
  float raw_vel;       // Velocidade crua medida (rad/s)
  float filtered_vel;  // Velocidade filtrada (rad/s) — usada pelo PID
  float error;         // Erro atual
  float integral;      // Acumulador integral
  float prev_error;    // Erro anterior (para derivativo)
  int pwm_output;      // PWM calculado
};

WheelPID wheels[4] = {0};

// Variáveis de controle
unsigned long last_pid_time = 0;
unsigned long last_command_time = 0;
const unsigned long WATCHDOG_TIMEOUT = 500;  // ms
bool use_pid = true;

// --- 4. INTERRUPÇÕES DE ENCODER ---
// Usando CHANGE no canal A apenas (1x resolução por borda)

// Variáveis de debounce (voláteis porque são usadas em ISR)
volatile unsigned long last_isr_fl = 0;
volatile unsigned long last_isr_fr = 0;
volatile unsigned long last_isr_rl = 0;
volatile unsigned long last_isr_rr = 0;
const unsigned long DEBOUNCE_US = 1000;  // Ignora pulsos mais rápidos que 1ms

void IRAM_ATTR isr_fl() {
  unsigned long now = micros();
  if (now - last_isr_fl < DEBOUNCE_US) return;
  last_isr_fl = now;
  if (digitalRead(PIN_FL_ENC_B) == digitalRead(PIN_FL_ENC_A)) {
    pos_fl = INV_ENC_FL ? pos_fl - 1 : pos_fl + 1;
  } else {
    pos_fl = INV_ENC_FL ? pos_fl + 1 : pos_fl - 1;
  }
}

void IRAM_ATTR isr_fr() {
  unsigned long now = micros();
  if (now - last_isr_fr < DEBOUNCE_US) return;
  last_isr_fr = now;
  if (digitalRead(PIN_FR_ENC_B) == digitalRead(PIN_FR_ENC_A)) {
    pos_fr = INV_ENC_FR ? pos_fr - 1 : pos_fr + 1;
  } else {
    pos_fr = INV_ENC_FR ? pos_fr + 1 : pos_fr - 1;
  }
}

void IRAM_ATTR isr_rl() {
  unsigned long now = micros();
  if (now - last_isr_rl < DEBOUNCE_US) return;
  last_isr_rl = now;
  if (digitalRead(PIN_RL_ENC_B) == digitalRead(PIN_RL_ENC_A)) {
    pos_rl = INV_ENC_RL ? pos_rl - 1 : pos_rl + 1;
  } else {
    pos_rl = INV_ENC_RL ? pos_rl + 1 : pos_rl - 1;
  }
}

void IRAM_ATTR isr_rr() {
  unsigned long now = micros();
  if (now - last_isr_rr < DEBOUNCE_US) return;
  last_isr_rr = now;
  if (digitalRead(PIN_RR_ENC_B) == digitalRead(PIN_RR_ENC_A)) {
    pos_rr = INV_ENC_RR ? pos_rr - 1 : pos_rr + 1;
  } else {
    pos_rr = INV_ENC_RR ? pos_rr + 1 : pos_rr - 1;
  }
}

// --- 5. CONTROLE DE MOTORES ---

void setMotor(int pinEn, int pinIn1, int pinIn2, int pwm) {
  if (pwm > 255) pwm = 255;
  if (pwm < -255) pwm = -255;

  if (abs(pwm) < 5) {
    analogWrite(pinEn, 0);
    digitalWrite(pinIn1, LOW);
    digitalWrite(pinIn2, LOW);
    return;
  }

  analogWrite(pinEn, abs(pwm));

  if (pwm > 0) {
    digitalWrite(pinIn1, HIGH);
    digitalWrite(pinIn2, LOW);
  } else {
    digitalWrite(pinIn1, LOW);
    digitalWrite(pinIn2, HIGH);
  }
}

void stopAll() {
  setMotor(PIN_FL_EN, PIN_FL_IN1, PIN_FL_IN2, 0);
  setMotor(PIN_FR_EN, PIN_FR_IN1, PIN_FR_IN2, 0);
  setMotor(PIN_RL_EN, PIN_RL_IN1, PIN_RL_IN2, 0);
  setMotor(PIN_RR_EN, PIN_RR_IN1, PIN_RR_IN2, 0);

  for (int i = 0; i < 4; i++) {
    wheels[i].target_vel = 0;
    wheels[i].integral = 0;
    wheels[i].prev_error = 0;
    wheels[i].pwm_output = 0;
    wheels[i].filtered_vel = 0;
  }
}

// --- 6. PID COM FILTRO ---

void readTicks(long ticks[4]) {
  noInterrupts();
  ticks[0] = pos_fl;
  ticks[1] = pos_fr;
  ticks[2] = pos_rl;
  ticks[3] = pos_rr;
  interrupts();
}

void updatePID(float dt) {
  long current_ticks[4];
  readTicks(current_ticks);

  for (int i = 0; i < 4; i++) {
    // 1. Medir velocidade crua
    long delta_ticks = current_ticks[i] - wheels[i].last_ticks;
    wheels[i].last_ticks = current_ticks[i];

    // As rodas traseiras têm encoders/reduções diferentes das dianteiras (reportam ~6.6x mais ticks)
    float rad_per_tick = (i < 2) ? RAD_PER_TICK_FRONT : RAD_PER_TICK_REAR;
    float raw_vel_medida = (delta_ticks * rad_per_tick) / dt;

    // --- CORREÇÕES DE HARDWARE DOS ENCODERS ---
    if (i == 2) {
      // RL: O pino 34 (Canal B) não tem pull-up interno e está flutuando.
      // Solução: Forçamos o sinal da velocidade a ser igual ao sinal do PWM aplicado!
      if (wheels[i].pwm_output < 0) {
        raw_vel_medida = -abs(raw_vel_medida);
      } else {
        raw_vel_medida = abs(raw_vel_medida);
      }
    }

    // --- BYPASS OPEN-LOOP PARA RR (ENCODER COM DEFEITO) ---
    // Como o encoder RR está gerando ruído extremo e revertendo o motor,
    // ignoramos a leitura dele e calculamos o PWM direto pela meta.
    if (i == 3) {
      float open_loop_pwm = (wheels[i].target_vel / 5.0) * 255.0;

      // Adiciona força de arranque (Feedforward) para não ficar "zumbindo"
      if (wheels[i].target_vel > 0.01)
        open_loop_pwm += 60;
      else if (wheels[i].target_vel < -0.01)
        open_loop_pwm -= 60;

      wheels[i].pwm_output = open_loop_pwm;
      if (wheels[i].pwm_output > 255) wheels[i].pwm_output = 255;
      if (wheels[i].pwm_output < -255) wheels[i].pwm_output = -255;

      // Pular todo o resto do PID para essa roda
      wheels[i].raw_vel = wheels[i].target_vel;
      wheels[i].filtered_vel = wheels[i].target_vel;
      continue;
    }

    wheels[i].raw_vel = raw_vel_medida;

    // 2. Filtrar velocidade (média exponencial)
    // Suaviza o ruído dos encoders de baixa resolução
    wheels[i].filtered_vel = VELOCITY_FILTER_ALPHA * wheels[i].raw_vel + (1.0 - VELOCITY_FILTER_ALPHA) * wheels[i].filtered_vel;

    // 3. Se target é zero, parar
    if (abs(wheels[i].target_vel) < 0.01) {
      wheels[i].integral = 0;
      wheels[i].prev_error = 0;
      wheels[i].pwm_output = 0;
      wheels[i].filtered_vel = 0;
      continue;
    }

    // 4. Calcular erro usando velocidade filtrada
    wheels[i].error = wheels[i].target_vel - wheels[i].filtered_vel;

    // 5. Termo Integral com anti-windup
    wheels[i].integral += wheels[i].error * dt;
    wheels[i].integral = constrain(wheels[i].integral, -MAX_INTEGRAL, MAX_INTEGRAL);

    // 6. Termo Derivativo (sobre o erro, não sobre a medição)
    float derivative = (wheels[i].error - wheels[i].prev_error) / dt;
    wheels[i].prev_error = wheels[i].error;

    // 7. Saída PID
    float pid_output = Kp * wheels[i].error + Ki * wheels[i].integral + Kd * derivative;

    // 8. Feedforward de fricção estática
    if (wheels[i].target_vel > 0.01) {
      pid_output += MIN_PWM;
    } else if (wheels[i].target_vel < -0.01) {
      pid_output -= MIN_PWM;
    }

    // 9. Clamp
    wheels[i].pwm_output = constrain((int)pid_output, -MAX_PWM, MAX_PWM);
  }
}

void applyMotorOutputs() {
  setMotor(PIN_FL_EN, PIN_FL_IN1, PIN_FL_IN2, INV_MOTOR_FL ? -wheels[0].pwm_output : wheels[0].pwm_output);
  setMotor(PIN_FR_EN, PIN_FR_IN1, PIN_FR_IN2, INV_MOTOR_FR ? -wheels[1].pwm_output : wheels[1].pwm_output);
  setMotor(PIN_RL_EN, PIN_RL_IN1, PIN_RL_IN2, INV_MOTOR_RL ? -wheels[2].pwm_output : wheels[2].pwm_output);
  setMotor(PIN_RR_EN, PIN_RR_IN1, PIN_RR_IN2, INV_MOTOR_RR ? -wheels[3].pwm_output : wheels[3].pwm_output);
}

// --- 7. SETUP ---

void setup() {
  Serial.begin(115200);

  pinMode(LED_STATUS, OUTPUT);
  digitalWrite(LED_STATUS, HIGH);

  // Configuração Motores
  pinMode(PIN_FL_EN, OUTPUT);
  pinMode(PIN_FL_IN1, OUTPUT);
  pinMode(PIN_FL_IN2, OUTPUT);
  pinMode(PIN_FR_EN, OUTPUT);
  pinMode(PIN_FR_IN1, OUTPUT);
  pinMode(PIN_FR_IN2, OUTPUT);
  pinMode(PIN_RL_EN, OUTPUT);
  pinMode(PIN_RL_IN1, OUTPUT);
  pinMode(PIN_RL_IN2, OUTPUT);
  pinMode(PIN_RR_EN, OUTPUT);
  pinMode(PIN_RR_IN1, OUTPUT);
  pinMode(PIN_RR_IN2, OUTPUT);

  // Configuração Encoders
  pinMode(PIN_FL_ENC_A, INPUT_PULLUP);
  pinMode(PIN_FL_ENC_B, INPUT_PULLUP);
  pinMode(PIN_FR_ENC_A, INPUT_PULLUP);
  pinMode(PIN_FR_ENC_B, INPUT_PULLUP);
  pinMode(PIN_RL_ENC_A, INPUT_PULLUP);
  pinMode(PIN_RL_ENC_B, INPUT_PULLUP);
  pinMode(PIN_RR_ENC_A, INPUT);
  pinMode(PIN_RR_ENC_B, INPUT);

  // Attach Interrupts (canal A apenas)
  attachInterrupt(digitalPinToInterrupt(PIN_FL_ENC_A), isr_fl, CHANGE);
  attachInterrupt(digitalPinToInterrupt(PIN_FR_ENC_A), isr_fr, CHANGE);
  attachInterrupt(digitalPinToInterrupt(PIN_RL_ENC_A), isr_rl, CHANGE);
  attachInterrupt(digitalPinToInterrupt(PIN_RR_ENC_A), isr_rr, CHANGE);

  // Inicializar ticks
  long initial_ticks[4];
  readTicks(initial_ticks);
  for (int i = 0; i < 4; i++) {
    wheels[i].last_ticks = initial_ticks[i];
  }

  stopAll();
  last_pid_time = micros();
  digitalWrite(LED_STATUS, LOW);
}

// --- 8. LOOP PRINCIPAL ---

void loop() {
  // 1. Processamento Serial
  if (Serial.available() > 0) {
    char cmd = Serial.read();

    if (cmd == 'v') {
      wheels[0].target_vel = Serial.parseFloat();
      wheels[1].target_vel = Serial.parseFloat();
      wheels[2].target_vel = Serial.parseFloat();
      wheels[3].target_vel = Serial.parseFloat();

      use_pid = true;
      last_command_time = millis();
      digitalWrite(LED_STATUS, !digitalRead(LED_STATUS));
    } else if (cmd == 'm') {
      int pwm_fl = Serial.parseInt();
      int pwm_fr = Serial.parseInt();
      int pwm_rl = Serial.parseInt();
      int pwm_rr = Serial.parseInt();

      use_pid = false;
      setMotor(PIN_FL_EN, PIN_FL_IN1, PIN_FL_IN2, INV_MOTOR_FL ? -pwm_fl : pwm_fl);
      setMotor(PIN_FR_EN, PIN_FR_IN1, PIN_FR_IN2, INV_MOTOR_FR ? -pwm_fr : pwm_fr);
      setMotor(PIN_RL_EN, PIN_RL_IN1, PIN_RL_IN2, INV_MOTOR_RL ? -pwm_rl : pwm_rl);
      setMotor(PIN_RR_EN, PIN_RR_IN1, PIN_RR_IN2, INV_MOTOR_RR ? -pwm_rr : pwm_rr);

      last_command_time = millis();
      digitalWrite(LED_STATUS, !digitalRead(LED_STATUS));
    } else if (cmd == 'e') {
      long ticks[4];
      readTicks(ticks);

      Serial.print("e ");
      Serial.print(ticks[0]);
      Serial.print(" ");
      Serial.print(ticks[1]);
      Serial.print(" ");
      Serial.print(ticks[2]);
      Serial.print(" ");
      Serial.print(ticks[3]);
      Serial.print(" ");
      Serial.println(micros());
    } else if (cmd == 'p') {
      Kp = Serial.parseFloat();
      Ki = Serial.parseFloat();
      Kd = Serial.parseFloat();
    }

    while (Serial.available() && Serial.peek() <= ' ') Serial.read();
  }

  // 2. Loop PID (~30Hz)
  unsigned long now = micros();
  if (use_pid && (now - last_pid_time >= PID_INTERVAL_US)) {
    float dt = (now - last_pid_time) / 1000000.0;
    last_pid_time = now;

    updatePID(dt);
    applyMotorOutputs();
  }

  // 3. Watchdog
  if (millis() - last_command_time > WATCHDOG_TIMEOUT) {
    stopAll();
    use_pid = false;
    digitalWrite(LED_STATUS, LOW);
  }
}
