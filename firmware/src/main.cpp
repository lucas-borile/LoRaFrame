#include <Arduino.h>
#include <Adafruit_SSD1306.h>
#include <RadioLib.h>
#include <SPI.h>
#include <Preferences.h>
#include <bootloader_random.h>
#include <esp_random.h>

#include "ble_link.h"
#include "protocol.h"

#ifndef LORA_FREQUENCY
#define LORA_FREQUENCY 915.0
#endif
#ifndef LORA_BANDWIDTH
#define LORA_BANDWIDTH 125.0
#endif
#ifndef LORA_SPREADING_FACTOR
#define LORA_SPREADING_FACTOR 9
#endif
#ifndef LORA_CODING_RATE
#define LORA_CODING_RATE 7
#endif
#ifndef LORA_TX_POWER
#define LORA_TX_POWER 14
#endif

constexpr int PIN_NSS = 8, PIN_SCK = 9, PIN_MOSI = 10, PIN_MISO = 11;
constexpr int PIN_RESET = 12, PIN_BUSY = 13, PIN_DIO1 = 14;
constexpr uint8_t MAX_RETRIES = 5;
constexpr uint32_t ACK_TIMEOUT_MS = 1500;

SX1262 radio = new Module(PIN_NSS, PIN_DIO1, PIN_RESET, PIN_BUSY);
lip::SerialDecoder serialDecoder;
uint32_t lastTransferId = 0;
uint16_t lastSequence = UINT16_MAX;
Adafruit_SSD1306 oled(128, 64, &Wire, RST_OLED);
bool oledAvailable = false;
uint32_t deviceId = 0;
char deviceName[16];
uint16_t bluetoothError = 0;
uint32_t lastImageActivity = 0;

void markImageActivity() {
  lastImageActivity = millis();
  analogWrite(LED_BUILTIN, 0);
}

void updateIdleFlame(bool pairing) {
  static uint32_t nextChange = 0;
  static uint8_t brightness = 0;
  const uint32_t now = millis();
  if (pairing || now - lastImageActivity < 16000) {
    if (brightness) analogWrite(LED_BUILTIN, 0);
    brightness = 0;
    return;
  }
  if (int32_t(now - nextChange) < 0) return;
  const uint32_t noise = esp_random();
  const uint8_t target = (noise & 7) == 0 ? 150 : 15 + ((noise >> 8) % 80);
  brightness = (brightness + target) / 2;
  analogWrite(LED_BUILTIN, brightness);
  nextChange = now + 25 + ((noise >> 16) % 80);
}

void loadIdentity() {
  Preferences settings;
  const bool opened = settings.begin("lora-image", false);
  if (opened) deviceId = settings.getUInt("device-id", 0);
  if (!deviceId) {
    bootloader_random_enable();
    do { deviceId = esp_random(); } while (!deviceId);
    bootloader_random_disable();
    if (opened) settings.putUInt("device-id", deviceId);
  }
  if (opened) settings.end();
  snprintf(deviceName, sizeof(deviceName), "Heltec-%08lX", (unsigned long)deviceId);
}

void showStatus(const char* status, const lip::Frame* frame = nullptr) {
  if (!oledAvailable || bleLink::pairingCode() != bleLink::noPairingCode) return;
  oled.clearDisplay();
  oled.setTextColor(SSD1306_WHITE);
  oled.setTextSize(1);
  oled.setCursor(0, 0);
  oled.printf("LoRa %.1f MHz\n", double(LORA_FREQUENCY));
  oled.setCursor(0, 19);
  oled.setTextSize(2);
  oled.print(status);
  if (frame) {
    oled.setTextSize(1);
    oled.setCursor(0, 47);
    oled.printf("Bloco %u/%u", unsigned(frame->sequence) + 1, unsigned(frame->total));
  } else {
    oled.setTextSize(1);
    oled.setCursor(0, 47);
    oled.print(deviceName);
  }
  oled.display();
}

void updatePairingDisplay(uint32_t code) {
  if (!oledAvailable) return;
  static uint32_t visibleCode = bleLink::noPairingCode;
  if (code == visibleCode) return;
  visibleCode = code;
  if (code == bleLink::noPairingCode) {
    showStatus("Pronto");
    return;
  }
  oled.clearDisplay();
  oled.setTextColor(SSD1306_WHITE);
  oled.setTextSize(1);
  oled.setCursor(0, 0);
  oled.print("Parear Bluetooth");
  oled.setTextSize(3);
  oled.setCursor(10, 18);
  oled.printf("%06lu", static_cast<unsigned long>(code));
  oled.setTextSize(1);
  oled.setCursor(0, 53);
  oled.print("Digite no computador");
  oled.display();
}

void serialWrite(const lip::Frame& frame) {
  uint8_t encoded[lip::MAX_FRAME];
  const size_t length = lip::encode(frame, encoded, sizeof(encoded));
  if (!length) return;
  if (bleLink::active()) bleLink::send(encoded, length);
  else Serial.write(encoded, length);
}

void sendIdentity() {
  lip::Frame ready{};
  ready.type = lip::READY;
  ready.transferId = deviceId;
  ready.sequence = bluetoothError;
  ready.payloadLength = strlen(deviceName);
  memcpy(ready.payload, deviceName, ready.payloadLength);
  serialWrite(ready);
}

bool radioWrite(const lip::Frame& frame) {
  uint8_t encoded[lip::MAX_FRAME];
  const size_t length = lip::encode(frame, encoded, sizeof(encoded));
  return length && radio.transmit(encoded, length) == RADIOLIB_ERR_NONE;
}

lip::Frame makeControl(lip::Type type, const lip::Frame& source) {
  lip::Frame control{};
  control.type = type;
  control.transferId = source.transferId;
  control.sequence = source.sequence;
  control.total = source.total;
  return control;
}

void reportError(const lip::Frame& source, const char* message) {
  lip::Frame error = makeControl(lip::ERROR, source);
  error.payloadLength = min(strlen(message), lip::MAX_PAYLOAD);
  memcpy(error.payload, message, error.payloadLength);
  serialWrite(error);
}

bool receiveRadio(lip::Frame& frame) {
  if (!digitalRead(PIN_DIO1)) return false;
  uint8_t packet[255];
  const size_t size = radio.getPacketLength();
  const int16_t state = radio.readData(packet, size);
  radio.startReceive();
  return state == RADIOLIB_ERR_NONE && size <= lip::MAX_FRAME &&
         lip::decode(packet, size, frame);
}

void handleIncomingRadio(const lip::Frame& incoming);

void sendFromHost(const lip::Frame& outgoing) {
  if (outgoing.type == lip::HELLO) {
    radioWrite(outgoing);
    radio.startReceive();
    return;
  }
  markImageActivity();
  if (outgoing.type <= lip::END) showStatus("Enviando", &outgoing);
  for (uint8_t attempt = 0; attempt < MAX_RETRIES; ++attempt) {
    const bool sent = radioWrite(outgoing);
    radio.startReceive();
    if (!sent) continue;
    const uint32_t deadline = millis() + ACK_TIMEOUT_MS;
    while ((int32_t)(deadline - millis()) > 0) {
      lip::Frame incoming{};
      if (!receiveRadio(incoming)) { delay(1); continue; }
      if (incoming.type == lip::ACK && incoming.transferId == outgoing.transferId &&
          incoming.sequence == outgoing.sequence && incoming.payloadLength == 1 &&
          incoming.payload[0] == outgoing.type) {
        serialWrite(incoming);
        if (outgoing.type == lip::END) showStatus("TX OK");
        return;
      }
      if (incoming.type != lip::ACK) handleIncomingRadio(incoming);
    }
  }
  reportError(outgoing, "radio: ACK timeout");
  showStatus("Sem ACK", &outgoing);
}

void handleIncomingRadio(const lip::Frame& incoming) {
  if (incoming.type == lip::HELLO) {
    serialWrite(incoming);
    return;
  }
  if (incoming.type == lip::ACK || incoming.type == lip::READY || incoming.type == lip::ERROR) return;
  markImageActivity();
  lip::Frame ack = makeControl(lip::ACK, incoming);
  ack.payloadLength = 1;
  ack.payload[0] = incoming.type;
  delay(20);
  radioWrite(ack);
  radio.startReceive();
  static lip::Type lastType = lip::READY;
  const bool duplicate = incoming.transferId == lastTransferId &&
                         incoming.sequence == lastSequence && incoming.type == lastType;
  if (!duplicate) {
    lastTransferId = incoming.transferId;
    lastSequence = incoming.sequence;
    lastType = incoming.type;
    serialWrite(incoming);
    if (incoming.type == lip::END) {
      showStatus("RX OK");
    } else if (incoming.type <= lip::DATA) {
      showStatus("Recebendo", &incoming);
    }
  }
}

void setup() {
  Serial.begin(115200);
  pinMode(LED_BUILTIN, OUTPUT);
  loadIdentity();
  pinMode(Vext, OUTPUT);
  digitalWrite(Vext, LOW);
  delay(10);
  if (Wire.begin(SDA_OLED, SCL_OLED, 400000)) {
    oledAvailable = oled.begin(SSD1306_SWITCHCAPVCC, 0x3C, true, false);
    Wire.beginTransmission(0x3C);
    oledAvailable = Wire.endTransmission() == 0 && oledAvailable;
  }
  showStatus("Iniciando");
  delay(500);
  SPI.begin(PIN_SCK, PIN_MISO, PIN_MOSI, PIN_NSS);
  const int16_t state = radio.begin(
      LORA_FREQUENCY, LORA_BANDWIDTH, LORA_SPREADING_FACTOR, LORA_CODING_RATE,
      RADIOLIB_SX126X_SYNC_WORD_PRIVATE, LORA_TX_POWER, 8, 1.8, false);
  if (state != RADIOLIB_ERR_NONE) {
    showStatus("Erro radio");
    lip::Frame startup{};
    startup.type = lip::ERROR;
    const String message = "radio init: " + String(state);
    startup.payloadLength = min(message.length(), lip::MAX_PAYLOAD);
    memcpy(startup.payload, message.c_str(), startup.payloadLength);
    serialWrite(startup);
    while (true) delay(1000);
  }
  radio.setDio2AsRfSwitch(true);
  bluetoothError = oledAvailable ? bleLink::begin(deviceName) : 8;
  radio.startReceive();
  sendIdentity();
  showStatus(bluetoothError ? "USB apenas" : "Pronto");
  lastImageActivity = millis() - 16000;
}

void loop() {
  const uint32_t code = bleLink::pairingCode();
  updatePairingDisplay(code);
  updateIdleFlame(code != bleLink::noPairingCode);
  lip::Frame hostFrame{};
  const bool bluetooth = bleLink::active();
  if (bluetooth ? bleLink::poll(hostFrame) : serialDecoder.poll(Serial, hostFrame)) {
    if (hostFrame.type == lip::READY) sendIdentity();
    else if (hostFrame.type != lip::ACK && hostFrame.type != lip::ERROR) sendFromHost(hostFrame);
    return;
  }
  lip::Frame incoming{};
  if (receiveRadio(incoming)) handleIncomingRadio(incoming);
  delay(1);
}

