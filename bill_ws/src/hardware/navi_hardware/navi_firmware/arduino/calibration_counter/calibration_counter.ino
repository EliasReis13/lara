// --- PINAGEM DOS ENCODERS B26FE ---
#define FL_ENC_A 32
#define FL_ENC_B 33
#define FR_ENC_A 23
#define FR_ENC_B 22
#define RL_ENC_A 5
#define RL_ENC_B 17
#define RR_ENC_A 34
#define RR_ENC_B 35

// Variáveis de Contagem
volatile long fl_count = 0;
volatile long fr_count = 0;
volatile long rl_count = 0;
volatile long rr_count = 0;

// Interrupções
void IRAM_ATTR fl_isr() { fl_count++; }
void IRAM_ATTR fr_isr() { fr_count++; }
void IRAM_ATTR rl_isr() { rl_count++; }
void IRAM_ATTR rr_isr() { rr_count++; }

void setup() {
  Serial.begin(115200);

  // Configura Pinos
  pinMode(FL_ENC_A, INPUT);
  pinMode(FL_ENC_B, INPUT);
  pinMode(FR_ENC_A, INPUT);
  pinMode(FR_ENC_B, INPUT);
  pinMode(RL_ENC_A, INPUT);
  pinMode(RL_ENC_B, INPUT);
  pinMode(RR_ENC_A, INPUT);
  pinMode(RR_ENC_B, INPUT);

  // Liga Interrupções
  attachInterrupt(digitalPinToInterrupt(FL_ENC_A), fl_isr, RISING);
  attachInterrupt(digitalPinToInterrupt(FR_ENC_A), fr_isr, RISING);
  attachInterrupt(digitalPinToInterrupt(RL_ENC_A), rl_isr, RISING);
  attachInterrupt(digitalPinToInterrupt(RR_ENC_A), rr_isr, RISING);

  Serial.println("=== INICIANDO CONTADOR DE TICKS ===");
  Serial.println("Gire a roda 10 vezes e anote o valor.");
}

void loop() {
  // Imprime a cada 200ms
  static unsigned long last_print = 0;
  if (millis() - last_print > 200) {
    Serial.print("FL: ");
    Serial.print(fl_count);
    Serial.print(" | FR: ");
    Serial.print(fr_count);
    Serial.print(" | RL: ");
    Serial.print(rl_count);
    Serial.print(" | RR: ");
    Serial.println(rr_count);
    last_print = millis();
  }
}