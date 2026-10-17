#include <ESP32Servo.h>

Servo myservoPlataforma;  // Inclinaçao da palataforma das cameras //create servo object to control a servo
Servo myservoGiro;        // giro da cabeça //create servo object to control a servo
Servo myservoInclinacao;  // incinaçao da cabeça // create servo object to control a servo

int servoPlataformaPin = 27;  // Servo inclinação plataforma
int servoGiroPin = 14;        // Servo giro cabeça
int servoInclinacaoPin = 12;  // Servo inclinação cabeça

// LED
#define LED_HEAD 2  // Led para indicar conexão

void setup() {
  Serial.begin(115200);
  // Allow allocation of all timers
  ESP32PWM::allocateTimer(0);
  ESP32PWM::allocateTimer(1);
  ESP32PWM::allocateTimer(2);
  ESP32PWM::allocateTimer(3);
  myservoPlataforma.setPeriodHertz(50);  // standard 50 hz servo
  myservoGiro.setPeriodHertz(50);        // standard 50 hz servo
  myservoInclinacao.setPeriodHertz(50);  // standard 50 hz servo

  myservoPlataforma.attach(servoPlataformaPin, 1000, 2000);  // attaches the servo on pin 18 to the servo object
  myservoGiro.attach(servoGiroPin, 1000, 2000);              // attaches the servo on pin 18 to the servo object
  myservoInclinacao.attach(servoInclinacaoPin, 1000, 2000);  // attaches the servo on pin 18 to the servo object
                                                             // using default min/max of 1000us and 2000us
                                                             // different servos may require different min/max settings
                                                             // for an accurate 0 to 180 sweep

  // define the LED pin as output and turn it on to indicate the system is running
  pinMode(LED_HEAD, OUTPUT);
  digitalWrite(LED_HEAD, HIGH);

  // center the servos at startup (90 degrees = 0 radians in ROS)
  myservoPlataforma.write(90);
  myservoGiro.write(90);
  myservoInclinacao.write(90);
}

void loop() {
  // verify if there is data available on the serial port
  if (Serial.available() > 0) {
    String data = Serial.readStringUntil('\n');

    // look for the commas to separate the values (expected format: "90,45,135")
    int firstCommaIndex = data.indexOf(',');
    int secondCommaIndex = data.indexOf(',', firstCommaIndex + 1);

    if (firstCommaIndex > 0 && secondCommaIndex > 0) {
      // extract the substrings and convert to integer
      int p = data.substring(0, firstCommaIndex).toInt();
      int g = data.substring(firstCommaIndex + 1, secondCommaIndex).toInt();
      int i = data.substring(secondCommaIndex + 1).toInt();

      // limit the values between 0 and 180 for physical safety of the servos
      p = constrain(p, 0, 180);
      g = constrain(g, 0, 180);
      i = constrain(i, 0, 180);

      // write new servo positions
      myservoPlataforma.write(p);
      myservoGiro.write(g);
      myservoInclinacao.write(i);
    }
  }
}
