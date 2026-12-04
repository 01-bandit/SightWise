// =============================================================================
// vl53l0x.h - driver for the ST VL53L0X time-of-flight distance sensor
//
// WHAT: a C++ port of the Pololu VL53L0X Arduino library (MIT licence,
//       github.com/pololu/vl53l0x-arduino), which is itself a condensed version
//       of ST's official API. It runs on Linux i2c-dev instead of Arduino Wire.
// WHY:  decision D31: sensors in C++ so the obstacle -> beep path avoids Python's
//       GIL and start-up costs. ST's full API is ~10k lines; Pololu's port keeps
//       only what is needed for ranging, which we can read and explain.
// HOW A VL53L0X MEASURES: it fires a 940 nm infrared laser pulse (a VCSEL) and
//       counts the photons coming back on an array of SPADs (single-photon
//       avalanche diodes). Distance = (speed of light x round-trip time) / 2.
//       Light travels 0.3 mm per picosecond, so 1 m needs a ~6.7 ns round trip;
//       the chip measures that internally and just gives us millimetres.
// USE:  init() once (calibration, ~50 ms), set_timing_budget(33000) - longer
//       budget = more photons = less noise but fewer readings per second; 33 ms
//       gives ~30 Hz - then start_continuous() and call read_range_mm() in a
//       loop. In back-to-back mode the chip starts the next measurement as soon
//       as one finishes, so a new value is ready every ~33 ms.
// =============================================================================
#pragma once

#include <cstdint>
#include <string>

#include "i2c_dev.h"

namespace sw {

class Vl53l0x {
public:
    static constexpr int kDefaultAddress = 0x29;

    // The device must already be opened at the chip's current address.
    explicit Vl53l0x(I2cDevice& dev) : dev_(dev) {}

    // Writes a new 7-bit address into the chip (lost on power-off / XSHUT low).
    bool set_address(int new_address);

    // Full init: model check, SPAD + reference calibration, default tuning.
    // io_2v8 = true sets the I/O pads for 2.8 V (the breakout's level shifter
    // works with the Pi's 3.3 V either way; Pololu's default is true).
    bool init(bool io_2v8, std::string* error);

    bool set_timing_budget(uint32_t budget_us);
    uint32_t timing_budget() const { return budget_us_; }

    bool start_continuous();  // back-to-back mode
    bool stop_continuous();

    // True if a new measurement is ready (RESULT_INTERRUPT_STATUS bits 0-2).
    bool data_ready(bool& ready);

    // Reads the latest result and clears the "data ready" interrupt.
    // Returns false on I2C error. mm = 8190/8191 when nothing is in range.
    bool read_result_mm(int& mm);

    // Polls data_ready() for up to timeout_ms, then read_result_mm().
    bool read_range_mm(int& mm, int timeout_ms);

private:
    struct SequenceStepEnables { bool tcc, msrc, dss, pre_range, final_range; };
    struct SequenceStepTimeouts {
        uint16_t pre_range_vcsel_period_pclks, final_range_vcsel_period_pclks;
        uint16_t msrc_dss_tcc_mclks, pre_range_mclks, final_range_mclks;
        uint32_t msrc_dss_tcc_us, pre_range_us, final_range_us;
    };

    bool w(uint8_t reg, uint8_t v);  // write8 that remembers failures in ok_
    uint8_t r(uint8_t reg);          // read8 that remembers failures in ok_
    uint16_t r16(uint8_t reg);

    bool get_spad_info(uint8_t& count, bool& type_is_aperture);
    bool get_sequence_step_enables(SequenceStepEnables& e);
    bool get_sequence_step_timeouts(const SequenceStepEnables& e, SequenceStepTimeouts& t);
    uint32_t get_timing_budget_from_chip();
    bool perform_single_ref_calibration(uint8_t vhv_init_byte);
    bool set_signal_rate_limit(float limit_mcps);
    uint8_t vcsel_period_pre_range();
    uint8_t vcsel_period_final_range();

    static uint16_t decode_timeout(uint16_t reg_val);
    static uint16_t encode_timeout(uint32_t timeout_mclks);
    static uint32_t timeout_mclks_to_us(uint16_t mclks, uint8_t vcsel_period_pclks);
    static uint32_t timeout_us_to_mclks(uint32_t us, uint8_t vcsel_period_pclks);

    I2cDevice& dev_;
    bool ok_ = true;          // false once any register access failed
    uint8_t stop_variable_ = 0;
    uint32_t budget_us_ = 0;
};

}  // namespace sw
