#include "protocol.h"

namespace lip {
namespace {

uint16_t read16(const uint8_t* p) { return uint16_t(p[0]) | (uint16_t(p[1]) << 8); }
uint32_t read32(const uint8_t* p) {
  return uint32_t(p[0]) | (uint32_t(p[1]) << 8) | (uint32_t(p[2]) << 16) | (uint32_t(p[3]) << 24);
}
void write16(uint8_t* p, uint16_t value) { p[0] = value; p[1] = value >> 8; }
void write32(uint8_t* p, uint32_t value) {
  p[0] = value; p[1] = value >> 8; p[2] = value >> 16; p[3] = value >> 24;
}

}  // namespace

uint32_t crc32(const uint8_t* data, size_t length) {
  uint32_t crc = 0xFFFFFFFF;
  for (size_t i = 0; i < length; ++i) {
    crc ^= data[i];
    for (uint8_t bit = 0; bit < 8; ++bit) crc = (crc >> 1) ^ (0xEDB88320UL & (-(int32_t)(crc & 1)));
  }
  return ~crc;
}

size_t encode(const Frame& frame, uint8_t* output, size_t capacity) {
  const size_t length = HEADER_SIZE + frame.payloadLength + CRC_SIZE;
  if (frame.payloadLength > MAX_PAYLOAD || capacity < length) return 0;
  output[0] = 'L'; output[1] = 'I'; output[2] = VERSION; output[3] = frame.type;
  write32(output + 4, frame.transferId);
  write16(output + 8, frame.sequence);
  write16(output + 10, frame.total);
  output[12] = frame.payloadLength;
  memcpy(output + HEADER_SIZE, frame.payload, frame.payloadLength);
  write32(output + HEADER_SIZE + frame.payloadLength, crc32(output + 2, HEADER_SIZE - 2 + frame.payloadLength));
  return length;
}

bool decode(const uint8_t* input, size_t length, Frame& frame) {
  if (length < HEADER_SIZE + CRC_SIZE || input[0] != 'L' || input[1] != 'I' || input[2] != VERSION) return false;
  const uint8_t payloadLength = input[12];
  if (payloadLength > MAX_PAYLOAD || length != HEADER_SIZE + payloadLength + CRC_SIZE) return false;
  if (read32(input + HEADER_SIZE + payloadLength) != crc32(input + 2, HEADER_SIZE - 2 + payloadLength)) return false;
  if (input[3] < META || input[3] > SAVED) return false;
  frame.type = static_cast<Type>(input[3]);
  frame.transferId = read32(input + 4);
  frame.sequence = read16(input + 8);
  frame.total = read16(input + 10);
  frame.payloadLength = payloadLength;
  memcpy(frame.payload, input + HEADER_SIZE, payloadLength);
  return true;
}

void SerialDecoder::resetFrom(uint8_t byte) {
  length_ = byte == 'L' ? 1 : 0;
  expected_ = 0;
  if (length_) buffer_[0] = byte;
}

bool SerialDecoder::poll(Stream& serial, Frame& frame) {
  while (serial.available()) {
    const uint8_t byte = serial.read();
    if (length_ == 0) { resetFrom(byte); continue; }
    if (length_ == 1 && byte != 'I') { resetFrom(byte); continue; }
    if (length_ >= MAX_FRAME) { resetFrom(byte); continue; }
    buffer_[length_++] = byte;
    if (length_ == HEADER_SIZE) {
      if (buffer_[2] != VERSION || buffer_[12] > MAX_PAYLOAD) { resetFrom(byte); continue; }
      expected_ = HEADER_SIZE + buffer_[12] + CRC_SIZE;
    }
    if (expected_ && length_ == expected_) {
      const bool valid = decode(buffer_, length_, frame);
      length_ = expected_ = 0;
      if (valid) return true;
    }
  }
  return false;
}

}  // namespace lip

