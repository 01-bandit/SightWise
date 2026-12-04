// =============================================================================
// i2c_dev.h - talk to one I2C device through Linux's /dev/i2c-N interface
//
// WHAT: I2cDevice opens /dev/i2c-1 for one 7-bit address and offers the register
//       reads/writes the VL53L0X driver needs (8/16/32-bit, multi-byte).
// WHY:  no Arduino Wire library on Linux. The kernel exposes each I2C bus as a
//       character device; the I2C_RDWR ioctl sends a list of messages as ONE bus
//       transaction. A register read is two messages: "write the register
//       index" then "read N bytes" joined by a REPEATED START (no STOP between),
//       which is exactly what the VL53L0X datasheet expects.
// HOW:  each sensor gets its own I2cDevice (own file descriptor + own address),
//       so the two ToF threads never share state; the kernel serialises access
//       to the bus itself. Multi-byte values on the VL53L0X are big-endian
//       (most significant byte first).
// =============================================================================
#pragma once

#include <cstdint>
#include <string>

namespace sw {

class I2cDevice {
public:
    I2cDevice() = default;
    ~I2cDevice();
    I2cDevice(const I2cDevice&) = delete;
    I2cDevice& operator=(const I2cDevice&) = delete;

    bool open(const std::string& bus, int address, std::string* error);
    void close();
    bool is_open() const { return fd_ >= 0; }
    int address() const { return addr_; }
    void set_address(int address) { addr_ = address; }  // after the chip was re-addressed

    // All return false on a bus error (NACK, unplugged wire...).
    bool write8(uint8_t reg, uint8_t value);
    bool write16(uint8_t reg, uint16_t value);
    bool write32(uint8_t reg, uint32_t value);
    bool write_multi(uint8_t reg, const uint8_t* data, int len);
    bool read8(uint8_t reg, uint8_t& value);
    bool read16(uint8_t reg, uint16_t& value);
    bool read_multi(uint8_t reg, uint8_t* data, int len);

private:
    int fd_ = -1;
    int addr_ = 0;
};

}  // namespace sw
