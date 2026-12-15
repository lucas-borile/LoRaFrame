#pragma once

#include "protocol.h"

namespace bleLink {
// Zero means the service is advertising. A nonzero value identifies the failed step.
uint16_t begin(const char* name);
bool active();
uint32_t pairingCode();
constexpr uint32_t noPairingCode = UINT32_MAX;
bool poll(lip::Frame& frame);
void send(const uint8_t* data, size_t size);
}
