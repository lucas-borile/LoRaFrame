#pragma once

#include <Arduino.h>

namespace lip {

constexpr uint8_t VERSION = 1;
constexpr size_t HEADER_SIZE = 13;
constexpr size_t CRC_SIZE = 4;
constexpr size_t MAX_PAYLOAD = 192;
constexpr size_t MAX_FRAME = HEADER_SIZE + MAX_PAYLOAD + CRC_SIZE;

enum Type : uint8_t {
  META = 1, DATA, END, ACK, ERROR, READY, HELLO, OFFER, ACCEPT, DECLINE, SAVED
};

struct Frame {
  Type type;
  uint32_t transferId;
  uint16_t sequence;
  uint16_t total;
  uint8_t payloadLength;
  uint8_t payload[MAX_PAYLOAD];
};

uint32_t crc32(const uint8_t* data, size_t length);
size_t encode(const Frame& frame, uint8_t* output, size_t capacity);
bool decode(const uint8_t* input, size_t length, Frame& frame);

class SerialDecoder {
 public:
  bool poll(Stream& serial, Frame& frame);

 private:
  uint8_t buffer_[MAX_FRAME];
  size_t length_ = 0;
  size_t expected_ = 0;
  void resetFrom(uint8_t byte);
};

}  // namespace lip

