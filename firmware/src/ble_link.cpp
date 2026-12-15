#include "ble_link.h"

#include <BLE.h>
#include <atomic>
#include <freertos/queue.h>
#include <host/ble_hs.h>

namespace bleLink {
namespace {
const BLEUUID serviceId("7ac30001-bdaf-4eef-a4cf-23eaab2c9150");
const BLEUUID writeId("7ac30002-bdaf-4eef-a4cf-23eaab2c9150");
const BLEUUID notifyId("7ac30003-bdaf-4eef-a4cf-23eaab2c9150");
constexpr size_t chunkSize = 19;
constexpr uint8_t finalChunk = 0x80;
BLECharacteristic output;
QueueHandle_t frames;
constexpr uint16_t noConnection = UINT16_MAX;
std::atomic<uint16_t> hostConnection{noConnection};
std::atomic<uint32_t> displayedCode{noPairingCode};
std::atomic<uint32_t> codeStarted{0};

void onWrite(BLECharacteristic characteristic, const BLEConnInfo& connection) {
  if (!connection.isEncrypted() || !connection.isAuthenticated()) return;
  static uint8_t buffer[lip::MAX_FRAME];
  static size_t used = 0;
  static uint8_t expected = 0;
  size_t size = 0;
  const uint8_t* value = characteristic.getValue(&size);
  if (!value || size < 2 || size > chunkSize + 1) return;
  const uint8_t index = value[0] & ~finalChunk;
  if (index == 0) {
    used = 0;
    expected = 0;
  }
  if (index != expected || used + size - 1 > sizeof(buffer)) return;
  memcpy(buffer + used, value + 1, size - 1);
  used += size - 1;
  ++expected;
  if (value[0] & finalChunk) {
    lip::Frame frame{};
    if (lip::decode(buffer, used, frame)) {
      uint16_t unclaimed = noConnection;
      hostConnection.compare_exchange_strong(unclaimed, connection.getHandle());
      if (hostConnection.load() == connection.getHandle()) xQueueSend(frames, &frame, 0);
    }
  }
}
}

uint16_t begin(const char* name) {
  frames = xQueueCreate(4, sizeof(lip::Frame));
  if (!frames) return 1;
  if (!BLE.begin(name)) return 2;
  auto security = BLE.getSecurity();
  security.setIOCapability(BLEIOCapability::DisplayOnly);
  security.setAuthenticationMode(true, true, true);
  security.setRandomPassKey();
  security.regenPassKeyOnConnect(true);
  security.onPassKeyDisplay([](const BLEConnInfo&, uint32_t code) {
    codeStarted.store(millis());
    displayedCode.store(code);
  });
  security.onAuthenticationComplete([](const BLEConnInfo&, bool) {
    displayedCode.store(noPairingCode);
  });
  BLEServer server = BLE.createServer();
  if (!server) return 3;
  BLEService service = server.createService(serviceId);
  if (!service) return 4;
  auto input = service.createCharacteristic(writeId, BLEProperty::Write, BLEPermission::WriteAuthenticated);
  output = service.createCharacteristic(notifyId, BLEProperty::Read | BLEProperty::Notify, BLEPermission::ReadAuthenticated);
  if (!input || !output) return 5;
  input.onWrite(onWrite);
  server.onDisconnect([](BLEServer server, const BLEConnInfo& connection, uint8_t) {
    displayedCode.store(noPairingCode);
    uint16_t handle = connection.getHandle();
    if (hostConnection.compare_exchange_strong(handle, noConnection)) xQueueReset(frames);
    server.startAdvertising();
  });
  if (!server.start()) return 6;
  auto advertising = BLE.getAdvertising();
  advertising.addServiceUUID(serviceId);
  advertising.setScanResponse(true);
  advertising.setName(name);
  return advertising.start() ? 0 : 7;
}

bool active() {
  return hostConnection.load() != noConnection;
}

uint32_t pairingCode() {
  const uint32_t code = displayedCode.load();
  return millis() - codeStarted.load() < 60000 ? code : noPairingCode;
}

bool poll(lip::Frame& frame) {
  return frames && xQueueReceive(frames, &frame, 0) == pdTRUE;
}

void send(const uint8_t* data, size_t size) {
  uint8_t chunk[chunkSize + 1];
  const uint16_t handle = hostConnection.load();
  if (handle == noConnection) return;
  for (size_t offset = 0; offset < size && hostConnection.load() == handle; offset += chunkSize) {
    const size_t count = min(chunkSize, size - offset);
    chunk[0] = offset / chunkSize;
    if (offset + count == size) chunk[0] |= finalChunk;
    memcpy(chunk + 1, data + offset, count);
    // The desktop subscribes before its first write. Send to that same central.
    auto* packet = ble_hs_mbuf_from_flat(chunk, count + 1);
    if (!packet || ble_gatts_notify_custom(handle, output.getHandle(), packet) != 0) break;
    delay(5);
  }
}
}
