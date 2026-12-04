// =============================================================================
// vl53l0x.cpp - VL53L0X init and ranging (port of Pololu's VL53L0X library)
//
// The register sequences below come from ST's API (via Pololu). Many registers
// are undocumented by ST; the comments say WHAT each block achieves, which is
// what ST's API source says about them. Reading order: init() top to bottom.
//
// Two ideas appear everywhere:
//  * "Page select": writing 0x01 to register 0xFF switches to a hidden register
//    page, 0x00 switches back. 0x80 = 0x01 / 0x00 = 0x01 open a "private"
//    access window. ST's code does this to reach internal NVM/tuning registers.
//  * Timing is counted in "MCLKs" (macro periods). One macro period is
//    2304 VCSEL periods, and one VCSEL period = vcsel_pclks x 1.655 ns, so
//        macro_period_ns = 2304 * vcsel_pclks * 1655 / 1000
//    e.g. pre-range VCSEL = 14 PCLKs -> 2304*14*1.655 = 53,383 ns = 53.4 us.
//    Timeouts are stored in a compressed float-like "(LSB << MSB) + 1" format.
// =============================================================================
#include "vl53l0x.h"

#include <chrono>
#include <thread>

namespace sw {

namespace {

// Named registers (from ST's vl53l0x_device.h / Pololu's regAddr enum).
enum Reg : uint8_t {
    SYSRANGE_START = 0x00,
    SYSTEM_SEQUENCE_CONFIG = 0x01,
    SYSTEM_INTERRUPT_CONFIG_GPIO = 0x0A,
    SYSTEM_INTERRUPT_CLEAR = 0x0B,
    RESULT_INTERRUPT_STATUS = 0x13,
    RESULT_RANGE_STATUS = 0x14,
    FINAL_RANGE_CONFIG_MIN_COUNT_RATE_RTN_LIMIT = 0x44,
    MSRC_CONFIG_TIMEOUT_MACROP = 0x46,
    PRE_RANGE_CONFIG_VCSEL_PERIOD = 0x50,
    PRE_RANGE_CONFIG_TIMEOUT_MACROP_HI = 0x51,
    MSRC_CONFIG_CONTROL = 0x60,
    FINAL_RANGE_CONFIG_VCSEL_PERIOD = 0x70,
    FINAL_RANGE_CONFIG_TIMEOUT_MACROP_HI = 0x71,
    GPIO_HV_MUX_ACTIVE_HIGH = 0x84,
    VHV_CONFIG_PAD_SCL_SDA__EXTSUP_HV = 0x89,
    I2C_SLAVE_DEVICE_ADDRESS = 0x8A,
    GLOBAL_CONFIG_SPAD_ENABLES_REF_0 = 0xB0,
    GLOBAL_CONFIG_REF_EN_START_SELECT = 0xB6,
    DYNAMIC_SPAD_NUM_REQUESTED_REF_SPAD = 0x4E,
    DYNAMIC_SPAD_REF_EN_START_OFFSET = 0x4F,
    IDENTIFICATION_MODEL_ID = 0xC0,
};

// ST's "DefaultTuningSettings" (vl53l0x_tuning.h): opaque analogue tuning values
// written once at init. Pairs of {register, value}; 0xFF switches page.
const uint8_t kTuning[][2] = {
    {0xFF, 0x01}, {0x00, 0x00}, {0xFF, 0x00}, {0x09, 0x00}, {0x10, 0x00}, {0x11, 0x00},
    {0x24, 0x01}, {0x25, 0xFF}, {0x75, 0x00}, {0xFF, 0x01}, {0x4E, 0x2C}, {0x48, 0x00},
    {0x30, 0x20}, {0xFF, 0x00}, {0x30, 0x09}, {0x54, 0x00}, {0x31, 0x04}, {0x32, 0x03},
    {0x40, 0x83}, {0x46, 0x25}, {0x60, 0x00}, {0x27, 0x00}, {0x50, 0x06}, {0x51, 0x00},
    {0x52, 0x96}, {0x56, 0x08}, {0x57, 0x30}, {0x61, 0x00}, {0x62, 0x00}, {0x64, 0x00},
    {0x65, 0x00}, {0x66, 0xA0}, {0xFF, 0x01}, {0x22, 0x32}, {0x47, 0x14}, {0x49, 0xFF},
    {0x4A, 0x00}, {0xFF, 0x00}, {0x7A, 0x0A}, {0x7B, 0x00}, {0x78, 0x21}, {0xFF, 0x01},
    {0x23, 0x34}, {0x42, 0x00}, {0x44, 0xFF}, {0x45, 0x26}, {0x46, 0x05}, {0x40, 0x40},
    {0x0E, 0x06}, {0x20, 0x1A}, {0x43, 0x40}, {0xFF, 0x00}, {0x34, 0x03}, {0x35, 0x44},
    {0xFF, 0x01}, {0x31, 0x04}, {0x4B, 0x09}, {0x4C, 0x05}, {0x4D, 0x04}, {0xFF, 0x00},
    {0x44, 0x00}, {0x45, 0x20}, {0x47, 0x08}, {0x48, 0x28}, {0x67, 0x00}, {0x70, 0x04},
    {0x71, 0x01}, {0x72, 0xFE}, {0x76, 0x00}, {0x77, 0x00}, {0xFF, 0x01}, {0x0D, 0x01},
    {0xFF, 0x00}, {0x80, 0x01}, {0x01, 0xF8}, {0xFF, 0x01}, {0x8E, 0x01}, {0x00, 0x01},
    {0xFF, 0x00}, {0x80, 0x00},
};

void sleep_ms(int ms) { std::this_thread::sleep_for(std::chrono::milliseconds(ms)); }

}  // namespace

bool Vl53l0x::w(uint8_t reg, uint8_t v) {
    if (!dev_.write8(reg, v)) ok_ = false;
    return ok_;
}

uint8_t Vl53l0x::r(uint8_t reg) {
    uint8_t v = 0;
    if (!dev_.read8(reg, v)) ok_ = false;
    return v;
}

uint16_t Vl53l0x::r16(uint8_t reg) {
    uint16_t v = 0;
    if (!dev_.read16(reg, v)) ok_ = false;
    return v;
}

bool Vl53l0x::set_address(int new_address) {
    // Register 0x8A holds the chip's 7-bit I2C address. After this write the
    // chip only answers at the new address, so the I2cDevice must follow.
    // The new address lives in RAM: pulling XSHUT low (or power loss) resets
    // the chip back to 0x29, which is why the boot sequence redoes it.
    if (!dev_.write8(I2C_SLAVE_DEVICE_ADDRESS, static_cast<uint8_t>(new_address & 0x7F))) return false;
    dev_.set_address(new_address);
    return true;
}

bool Vl53l0x::init(bool io_2v8, std::string* error) {
    auto fail = [&](const char* why) {
        if (error) *error = why;
        return false;
    };
    ok_ = true;

    // 1. Is this really a VL53L0X? Its model id register always reads 0xEE.
    uint8_t model = r(IDENTIFICATION_MODEL_ID);
    if (!ok_) return fail("no I2C answer (wiring / address / XSHUT?)");
    if (model != 0xEE) return fail("model id is not 0xEE (not a VL53L0X?)");

    // 2. "DataInit": optional 2.8 V I/O mode (bit 0 of the pad config register).
    if (io_2v8) w(VHV_CONFIG_PAD_SCL_SDA__EXTSUP_HV, r(VHV_CONFIG_PAD_SCL_SDA__EXTSUP_HV) | 0x01);

    // Set I2C standard mode.
    w(0x88, 0x00);

    // Read the chip's "stop variable" from a private register (0x91). It must be
    // written back every time ranging starts (start_continuous), as ST's API does.
    w(0x80, 0x01);
    w(0xFF, 0x01);
    w(0x00, 0x00);
    stop_variable_ = r(0x91);
    w(0x00, 0x01);
    w(0xFF, 0x00);
    w(0x80, 0x00);

    // Disable the MSRC and pre-range signal-rate limit checks (bits 1 and 4).
    // These checks reject weak returns early; ST's default turns them off.
    w(MSRC_CONFIG_CONTROL, r(MSRC_CONFIG_CONTROL) | 0x12);

    // Final-range signal-rate limit = 0.25 MCPS (mega counts per second): returns
    // weaker than this are reported as "out of range" instead of a noisy value.
    set_signal_rate_limit(0.25f);

    w(SYSTEM_SEQUENCE_CONFIG, 0xFF);  // enable all sequence steps for now

    // 3. "StaticInit": reference SPAD setup. The chip has a small array of
    // reference SPADs that look at the laser directly (not at the target), used
    // to measure the laser's own timing. The factory stored how many SPADs to
    // enable and of which type (aperture or not) in NVM; we read that and build
    // the 48-bit enable map: skip the first 12 SPADs for aperture type, then
    // enable `spad_count` SPADs that the factory map marks as good.
    uint8_t spad_count = 0;
    bool spad_aperture = false;
    if (!get_spad_info(spad_count, spad_aperture)) return fail("SPAD info timeout");

    uint8_t ref_spad_map[6] = {0};
    if (!dev_.read_multi(GLOBAL_CONFIG_SPAD_ENABLES_REF_0, ref_spad_map, 6)) return fail("I2C error reading SPAD map");

    w(0xFF, 0x01);
    w(DYNAMIC_SPAD_REF_EN_START_OFFSET, 0x00);
    w(DYNAMIC_SPAD_NUM_REQUESTED_REF_SPAD, 0x2C);
    w(0xFF, 0x00);
    w(GLOBAL_CONFIG_REF_EN_START_SELECT, 0xB4);

    uint8_t first_spad = spad_aperture ? 12 : 0;
    uint8_t enabled = 0;
    for (uint8_t i = 0; i < 48; ++i) {
        // bit i lives in byte i/8, bit position i%8
        if (i < first_spad || enabled == spad_count) {
            ref_spad_map[i / 8] &= static_cast<uint8_t>(~(1 << (i % 8)));  // disable
        } else if ((ref_spad_map[i / 8] >> (i % 8)) & 0x1) {
            ++enabled;  // keep this good SPAD enabled
        }
    }
    if (!dev_.write_multi(GLOBAL_CONFIG_SPAD_ENABLES_REF_0, ref_spad_map, 6)) return fail("I2C error writing SPAD map");

    // 4. Default tuning settings (analogue front-end values from ST).
    for (const auto& kv : kTuning) w(kv[0], kv[1]);

    // 5. Interrupt = "new sample ready", GPIO1 pin active LOW (bit 4 cleared).
    // On our board GPIO1 is wired to the Pi (INT1 = GPIO26, INT2 = GPIO6).
    w(SYSTEM_INTERRUPT_CONFIG_GPIO, 0x04);
    w(GPIO_HV_MUX_ACTIVE_HIGH, r(GPIO_HV_MUX_ACTIVE_HIGH) & ~0x10);
    w(SYSTEM_INTERRUPT_CLEAR, 0x01);

    // 6. Turn off the MSRC and TCC steps (0xE8 = final range + pre range + DSS)
    // and recompute the final-range timeout so the total budget stays the same.
    budget_us_ = get_timing_budget_from_chip();
    w(SYSTEM_SEQUENCE_CONFIG, 0xE8);
    set_timing_budget(budget_us_);

    // 7. "PerformRefCalibration": VHV (temperature/voltage) calibration, then
    // phase calibration. Each runs one internal measurement.
    w(SYSTEM_SEQUENCE_CONFIG, 0x01);
    if (!perform_single_ref_calibration(0x40)) return fail("VHV calibration timeout");
    w(SYSTEM_SEQUENCE_CONFIG, 0x02);
    if (!perform_single_ref_calibration(0x00)) return fail("phase calibration timeout");
    w(SYSTEM_SEQUENCE_CONFIG, 0xE8);  // restore the normal sequence

    if (!ok_) return fail("I2C error during init");
    return true;
}

bool Vl53l0x::set_signal_rate_limit(float limit_mcps) {
    if (limit_mcps < 0 || limit_mcps > 511.99f) return false;
    // Register format is fixed point Q9.7: value = limit * 2^7.
    // 0.25 MCPS -> 0.25 * 128 = 32 = 0x0020.
    if (!dev_.write16(FINAL_RANGE_CONFIG_MIN_COUNT_RATE_RTN_LIMIT, static_cast<uint16_t>(limit_mcps * (1 << 7)))) {
        ok_ = false;
        return false;
    }
    return true;
}

bool Vl53l0x::get_spad_info(uint8_t& count, bool& type_is_aperture) {
    // Private-page dance from ST's API to read the factory SPAD info (reg 0x92).
    w(0x80, 0x01);
    w(0xFF, 0x01);
    w(0x00, 0x00);
    w(0xFF, 0x06);
    w(0x83, r(0x83) | 0x04);
    w(0xFF, 0x07);
    w(0x81, 0x01);
    w(0x80, 0x01);
    w(0x94, 0x6b);
    w(0x83, 0x00);
    auto start = std::chrono::steady_clock::now();
    while (r(0x83) == 0x00) {  // wait until the NVM read is done
        if (!ok_ || std::chrono::steady_clock::now() - start > std::chrono::milliseconds(500)) return false;
    }
    w(0x83, 0x01);
    uint8_t tmp = r(0x92);
    count = tmp & 0x7F;                     // bits 0-6: number of SPADs
    type_is_aperture = (tmp >> 7) & 0x01;   // bit 7: SPAD type
    w(0x81, 0x00);
    w(0xFF, 0x06);
    w(0x83, r(0x83) & ~0x04);
    w(0xFF, 0x01);
    w(0x00, 0x01);
    w(0xFF, 0x00);
    w(0x80, 0x00);
    return ok_;
}

bool Vl53l0x::perform_single_ref_calibration(uint8_t vhv_init_byte) {
    w(SYSRANGE_START, 0x01 | vhv_init_byte);  // bit 0 = start a single measurement
    auto start = std::chrono::steady_clock::now();
    while ((r(RESULT_INTERRUPT_STATUS) & 0x07) == 0) {
        if (!ok_ || std::chrono::steady_clock::now() - start > std::chrono::milliseconds(500)) return false;
    }
    w(SYSTEM_INTERRUPT_CLEAR, 0x01);
    w(SYSRANGE_START, 0x00);
    return ok_;
}

// The sequence config register says which measurement steps run per range:
// TCC (target centre check), MSRC (minimum signal rate check), DSS (dynamic
// SPAD selection), pre-range and final-range.
bool Vl53l0x::get_sequence_step_enables(SequenceStepEnables& e) {
    uint8_t sc = r(SYSTEM_SEQUENCE_CONFIG);
    e.tcc = (sc >> 4) & 1;
    e.dss = (sc >> 3) & 1;
    e.msrc = (sc >> 2) & 1;
    e.pre_range = (sc >> 6) & 1;
    e.final_range = (sc >> 7) & 1;
    return ok_;
}

// The register holds (period_pclks / 2) - 1, so decode = (reg + 1) * 2.
uint8_t Vl53l0x::vcsel_period_pre_range() { return static_cast<uint8_t>((r(PRE_RANGE_CONFIG_VCSEL_PERIOD) + 1) << 1); }
uint8_t Vl53l0x::vcsel_period_final_range() { return static_cast<uint8_t>((r(FINAL_RANGE_CONFIG_VCSEL_PERIOD) + 1) << 1); }

bool Vl53l0x::get_sequence_step_timeouts(const SequenceStepEnables& e, SequenceStepTimeouts& t) {
    t.pre_range_vcsel_period_pclks = vcsel_period_pre_range();
    t.msrc_dss_tcc_mclks = static_cast<uint16_t>(r(MSRC_CONFIG_TIMEOUT_MACROP) + 1);
    t.msrc_dss_tcc_us = timeout_mclks_to_us(t.msrc_dss_tcc_mclks, static_cast<uint8_t>(t.pre_range_vcsel_period_pclks));
    t.pre_range_mclks = decode_timeout(r16(PRE_RANGE_CONFIG_TIMEOUT_MACROP_HI));
    t.pre_range_us = timeout_mclks_to_us(t.pre_range_mclks, static_cast<uint8_t>(t.pre_range_vcsel_period_pclks));
    t.final_range_vcsel_period_pclks = vcsel_period_final_range();
    t.final_range_mclks = decode_timeout(r16(FINAL_RANGE_CONFIG_TIMEOUT_MACROP_HI));
    // The stored final-range timeout INCLUDES the pre-range time; subtract it.
    if (e.pre_range) t.final_range_mclks = static_cast<uint16_t>(t.final_range_mclks - t.pre_range_mclks);
    t.final_range_us = timeout_mclks_to_us(t.final_range_mclks, static_cast<uint8_t>(t.final_range_vcsel_period_pclks));
    return ok_;
}

// Fixed per-step overheads in microseconds, from ST's API.
namespace {
constexpr uint32_t kStartOverhead = 1910, kEndOverhead = 960, kMsrcOverhead = 660, kTccOverhead = 590,
                   kDssOverhead = 690, kPreRangeOverhead = 660, kFinalRangeOverhead = 550;
}

// Total measurement time = overheads + the time of every enabled step.
uint32_t Vl53l0x::get_timing_budget_from_chip() {
    SequenceStepEnables e{};
    SequenceStepTimeouts t{};
    get_sequence_step_enables(e);
    get_sequence_step_timeouts(e, t);
    uint32_t budget = kStartOverhead + kEndOverhead;
    if (e.tcc) budget += t.msrc_dss_tcc_us + kTccOverhead;
    if (e.dss) budget += 2 * (t.msrc_dss_tcc_us + kDssOverhead);
    else if (e.msrc) budget += t.msrc_dss_tcc_us + kMsrcOverhead;
    if (e.pre_range) budget += t.pre_range_us + kPreRangeOverhead;
    if (e.final_range) budget += t.final_range_us + kFinalRangeOverhead;
    return budget;
}

// To get a wanted total budget we keep every other step as is and give the
// final-range step whatever time is left: final_us = budget - (everything else).
bool Vl53l0x::set_timing_budget(uint32_t budget_us) {
    if (budget_us < 20000) return false;  // ST's minimum
    SequenceStepEnables e{};
    SequenceStepTimeouts t{};
    get_sequence_step_enables(e);
    get_sequence_step_timeouts(e, t);
    uint32_t used = kStartOverhead + kEndOverhead;
    if (e.tcc) used += t.msrc_dss_tcc_us + kTccOverhead;
    if (e.dss) used += 2 * (t.msrc_dss_tcc_us + kDssOverhead);
    else if (e.msrc) used += t.msrc_dss_tcc_us + kMsrcOverhead;
    if (e.pre_range) used += t.pre_range_us + kPreRangeOverhead;
    if (e.final_range) {
        used += kFinalRangeOverhead;
        if (used > budget_us) return false;  // requested budget too small
        uint32_t final_us = budget_us - used;
        uint32_t final_mclks = timeout_us_to_mclks(final_us, static_cast<uint8_t>(t.final_range_vcsel_period_pclks));
        if (e.pre_range) final_mclks += t.pre_range_mclks;  // stored value includes pre-range
        if (!dev_.write16(FINAL_RANGE_CONFIG_TIMEOUT_MACROP_HI, encode_timeout(final_mclks))) ok_ = false;
        budget_us_ = budget_us;
    }
    return ok_;
}

// Timeout register format: value = (LSB << MSB) + 1 mclks, where MSB is the
// high byte and LSB the low byte. E.g. 0x0302 -> (2 << 3) + 1 = 17 mclks.
uint16_t Vl53l0x::decode_timeout(uint16_t reg_val) {
    return static_cast<uint16_t>(((reg_val & 0x00FF) << ((reg_val & 0xFF00) >> 8)) + 1);
}

// Inverse: shift (mclks - 1) right until it fits in 8 bits, counting shifts.
uint16_t Vl53l0x::encode_timeout(uint32_t timeout_mclks) {
    if (timeout_mclks == 0) return 0;
    uint32_t ls = timeout_mclks - 1;
    uint16_t ms = 0;
    while ((ls & 0xFFFFFF00) > 0) {
        ls >>= 1;
        ++ms;
    }
    return static_cast<uint16_t>((ms << 8) | (ls & 0xFF));
}

// macro period (ns) = 2304 * vcsel_pclks * 1.655 ns, rounded.
static uint32_t macro_period_ns(uint8_t vcsel_period_pclks) {
    return ((2304u * vcsel_period_pclks * 1655u) + 500u) / 1000u;
}

uint32_t Vl53l0x::timeout_mclks_to_us(uint16_t mclks, uint8_t vcsel_period_pclks) {
    uint32_t mp = macro_period_ns(vcsel_period_pclks);
    return static_cast<uint32_t>(((uint64_t{mclks} * mp) + 500) / 1000);  // ns -> us, rounded
}

uint32_t Vl53l0x::timeout_us_to_mclks(uint32_t us, uint8_t vcsel_period_pclks) {
    uint32_t mp = macro_period_ns(vcsel_period_pclks);
    return static_cast<uint32_t>(((uint64_t{us} * 1000) + (mp / 2)) / mp);  // us -> ns, / period, rounded
}

bool Vl53l0x::start_continuous() {
    ok_ = true;
    w(0x80, 0x01);
    w(0xFF, 0x01);
    w(0x00, 0x00);
    w(0x91, stop_variable_);  // restore the value read in init()
    w(0x00, 0x01);
    w(0xFF, 0x00);
    w(0x80, 0x00);
    // 0x02 = back-to-back mode: measure continuously, as fast as the budget allows.
    w(SYSRANGE_START, 0x02);
    return ok_;
}

bool Vl53l0x::stop_continuous() {
    ok_ = true;
    w(SYSRANGE_START, 0x01);  // single-shot mode request ends continuous ranging
    w(0xFF, 0x01);
    w(0x00, 0x00);
    w(0x91, 0x00);
    w(0x00, 0x01);
    w(0xFF, 0x00);
    return ok_;
}

bool Vl53l0x::data_ready(bool& ready) {
    uint8_t s = 0;
    if (!dev_.read8(RESULT_INTERRUPT_STATUS, s)) return false;
    ready = (s & 0x07) != 0;
    return true;
}

bool Vl53l0x::read_result_mm(int& mm) {
    // The range is a 16-bit value 10 bytes into the result block (0x14 + 10 = 0x1E).
    uint16_t range = 0;
    if (!dev_.read16(RESULT_RANGE_STATUS + 10, range)) return false;
    if (!dev_.write8(SYSTEM_INTERRUPT_CLEAR, 0x01)) return false;  // ready for the next sample
    mm = range;
    return true;
}

bool Vl53l0x::read_range_mm(int& mm, int timeout_ms) {
    auto start = std::chrono::steady_clock::now();
    while (true) {
        bool ready = false;
        if (!data_ready(ready)) return false;
        if (ready) return read_result_mm(mm);
        if (std::chrono::steady_clock::now() - start > std::chrono::milliseconds(timeout_ms)) return false;
        sleep_ms(1);  // a poll costs ~0.3 ms of bus time at 100 kHz; 1 ms keeps the bus free
    }
}

}  // namespace sw
