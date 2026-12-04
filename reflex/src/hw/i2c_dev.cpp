// =============================================================================
// i2c_dev.cpp - Linux i2c-dev implementation (see i2c_dev.h)
// =============================================================================
#include "i2c_dev.h"

#include <cerrno>
#include <cstring>
#include <fcntl.h>
#include <linux/i2c-dev.h>
#include <linux/i2c.h>
#include <sys/ioctl.h>
#include <unistd.h>

namespace sw {

I2cDevice::~I2cDevice() { close(); }

bool I2cDevice::open(const std::string& bus, int address, std::string* error) {
    close();
    fd_ = ::open(bus.c_str(), O_RDWR | O_CLOEXEC);
    if (fd_ < 0) {
        if (error) *error = "open " + bus + ": " + std::strerror(errno);
        return false;
    }
    addr_ = address;
    return true;
}

void I2cDevice::close() {
    if (fd_ >= 0) ::close(fd_);
    fd_ = -1;
}

bool I2cDevice::write_multi(uint8_t reg, const uint8_t* data, int len) {
    // One message: [reg, data0, data1, ...]. The chip auto-increments the
    // register index after each byte.
    uint8_t buf[64];
    if (len < 0 || len > 63) return false;
    buf[0] = reg;
    std::memcpy(buf + 1, data, static_cast<std::size_t>(len));
    i2c_msg msg{};
    msg.addr = static_cast<uint16_t>(addr_);
    msg.flags = 0;  // write
    msg.len = static_cast<uint16_t>(len + 1);
    msg.buf = buf;
    i2c_rdwr_ioctl_data xfer{&msg, 1};
    return ::ioctl(fd_, I2C_RDWR, &xfer) == 1;  // returns number of messages done
}

bool I2cDevice::read_multi(uint8_t reg, uint8_t* data, int len) {
    // Two messages in one transaction: write the register index, then (after a
    // repeated start) read len bytes.
    i2c_msg msgs[2]{};
    msgs[0].addr = static_cast<uint16_t>(addr_);
    msgs[0].flags = 0;
    msgs[0].len = 1;
    msgs[0].buf = &reg;
    msgs[1].addr = static_cast<uint16_t>(addr_);
    msgs[1].flags = I2C_M_RD;
    msgs[1].len = static_cast<uint16_t>(len);
    msgs[1].buf = data;
    i2c_rdwr_ioctl_data xfer{msgs, 2};
    return ::ioctl(fd_, I2C_RDWR, &xfer) == 2;
}

bool I2cDevice::write8(uint8_t reg, uint8_t value) { return write_multi(reg, &value, 1); }

bool I2cDevice::write16(uint8_t reg, uint16_t value) {
    uint8_t b[2] = {static_cast<uint8_t>(value >> 8), static_cast<uint8_t>(value)};  // big-endian
    return write_multi(reg, b, 2);
}

bool I2cDevice::write32(uint8_t reg, uint32_t value) {
    uint8_t b[4] = {static_cast<uint8_t>(value >> 24), static_cast<uint8_t>(value >> 16),
                    static_cast<uint8_t>(value >> 8), static_cast<uint8_t>(value)};
    return write_multi(reg, b, 4);
}

bool I2cDevice::read8(uint8_t reg, uint8_t& value) { return read_multi(reg, &value, 1); }

bool I2cDevice::read16(uint8_t reg, uint16_t& value) {
    uint8_t b[2];
    if (!read_multi(reg, b, 2)) return false;
    value = static_cast<uint16_t>((b[0] << 8) | b[1]);
    return true;
}

}  // namespace sw
