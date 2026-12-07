const unsigned long PERIOD = 4000;
unsigned long lastSample = 0;
void setup() { Serial.begin(115200); pinMode(A0, INPUT); pinMode(A1, INPUT); }
void loop() {
  unsigned long now = micros();
  if (now - lastSample >= PERIOD) {
    lastSample = now;
    Serial.print(analogRead(A0)); Serial.print(','); Serial.println(analogRead(A1));
  }
}
