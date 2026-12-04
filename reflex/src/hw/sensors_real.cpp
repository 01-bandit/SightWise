// =============================================================================
// sensors_real.cpp - the real sensors on the Pi: 2 x VL53L0X + HC-SR04
//
// WHAT: starts three threads that read the hardware and post into the hub:
//       tof_left  (VL53L0X #1, re-addressed to 0x30)
//       tof_right (VL53L0X #2, stays at 0x29)
//       sonar     (HC-SR04 on TRIG GPIO23 / ECHO GPIO24)
// WHY:  this is the latency-critical input of the beep path (D31).
//
// XSHUT RE-ADDRESSING (why it is needed): every VL53L0X wakes up at I2C address
//   0x29. Two chips on one bus at the same address would answer together and
//   corrupt each other. Each chip has an XSHUT ("shutdown") pin: held LOW, the
//   chip is off and ignores the bus. So at boot we:
//     1. drive both XSHUT pins LOW  -> both chips off (and reset to 0x29)
//     2. raise XSHUT #1 (GPIO21)    -> only the LEFT chip is alive, at 0x29
//     3. write 0x30 into its address register -> LEFT now answers at 0x30
//     4. raise XSHUT #2 (GPIO16)    -> the RIGHT chip wakes at 0x29; no clash
//   `i2cdetect -y 1` should then show 0x29, 0x30 (and the INA219 at 0x40).
//   The XSHUT lines stay requested (driven HIGH) while sw-reflex runs.
//
// TOF READ LOOP: the chips run in back-to-back mode (a new range every ~33 ms).
//   When a sample is ready the chip pulls its GPIO1 pin LOW (INT1 = GPIO26,
//   INT2 = GPIO6). We wait for that falling edge with libgpiod, which costs no
//   CPU while waiting and gives the kernel timestamp of the moment the sample
//   was ready. If the INT wire turns out not to work, we fall back to polling
//   the status register every 1 ms over I2C.
//
// HC-SR04 READ LOOP (every 66 ms, so each ping's echoes have died out before the
//   next one; the floor echo itself returns in ~14 ms):
//     1. drain stale edge events
//     2. TRIG high for 10 us, then low (the module then sends 8 x 40 kHz cycles)
//     3. wait for ECHO's rising edge, then its falling edge
//     4. width = t_fall - t_rise, both KERNEL timestamps -> no scheduling jitter
//     5. distance = width_us * 0.1715 mm; no falling edge within 30 ms = none
// =============================================================================
#include <atomic>
#include <chrono>
#include <memory>
#include <thread>
#include <vector>

#include "../core/clock.h"
#include "../core/log.h"
#include "../core/sonar_math.h"
#include "gpio.h"
#include "i2c_dev.h"
#include "sensors.h"
#include "vl53l0x.h"

namespace sw {

namespace {

void sleep_ms(int ms) { std::this_thread::sleep_for(std::chrono::milliseconds(ms)); }

struct TofUnit {
    const char* name = "";
    int addr = 0x29;
    int int_pin = -1;
    bool enabled = true;
    I2cDevice dev;
    std::unique_ptr<Vl53l0x> chip;
    GpioRequest int_line;
    bool use_int = false;
    bool ok = false;
};

class RealSensors : public SensorSource {
public:
    explicit RealSensors(const Settings& s) : s_(s) {
        left_.name = "tof_left";
        left_.addr = s.tof_hw.left_addr;
        left_.int_pin = s.tof_hw.left_int;
        left_.enabled = s.tof_hw.left_enabled;
        right_.name = "tof_right";
        right_.addr = s.tof_hw.right_addr;
        right_.int_pin = s.tof_hw.right_int;
        right_.enabled = s.tof_hw.right_enabled;
    }
    ~RealSensors() override { stop(); }

    std::string name() const override { return "real"; }

    bool start(SensorHub& hub, std::string* error) override {
        if (!GpioRequest::available()) {
            if (error) *error = "sw-reflex was built without libgpiod: real sensors unavailable (use --fake)";
            return false;
        }
        running_ = true;
        if (left_.enabled || right_.enabled) boot_tofs();
        if (left_.enabled) threads_.emplace_back([this, &hub] { tof_loop(left_, hub.tof_left); });
        if (right_.enabled) threads_.emplace_back([this, &hub] { tof_loop(right_, hub.tof_right); });
        if (s_.sonar_hw.enabled) threads_.emplace_back([this, &hub] { sonar_loop(hub.sonar); });
        return true;
    }

    void stop() override {
        running_ = false;
        for (auto& t : threads_)
            if (t.joinable()) t.join();
        threads_.clear();
        for (TofUnit* u : {&left_, &right_})
            if (u->chip && u->ok) u->chip->stop_continuous();
    }

private:
    // ---------------------------------------------------------------- ToF boot
    void boot_tofs() {
        std::string err;
        const auto& hw = s_.tof_hw;
        unsigned lx = static_cast<unsigned>(hw.left_xshut), rx = static_cast<unsigned>(hw.right_xshut);
        // Step 1: both XSHUT low = both chips held in reset.
        if (!xshut_.request_outputs(hw.gpiochip, {lx, rx}, false, &err)) {
            logf("tof", "XSHUT request failed (%s); trying the sensors without reset control", err.c_str());
        } else {
            sleep_ms(10);
        }
        // Step 2+3: wake LEFT alone and move it to its own address.
        if (left_.enabled) {
            xshut_.set(lx, true);
            sleep_ms(5);  // datasheet boot time is 1.2 ms max; 5 ms is a safe margin
            if (open_at(left_, Vl53l0x::kDefaultAddress) && left_.addr != Vl53l0x::kDefaultAddress) {
                Vl53l0x tmp(left_.dev);
                if (tmp.set_address(left_.addr))
                    logf("tof", "tof_left moved 0x29 -> 0x%02x", left_.addr);
                else
                    logf("tof", "tof_left: could not change address (not answering at 0x29?)");
            }
        }
        // Step 4: wake RIGHT; it stays at 0x29 (or is moved if configured).
        if (right_.enabled) {
            xshut_.set(rx, true);
            sleep_ms(5);
            if (open_at(right_, Vl53l0x::kDefaultAddress) && right_.addr != Vl53l0x::kDefaultAddress) {
                Vl53l0x tmp(right_.dev);
                if (tmp.set_address(right_.addr)) logf("tof", "tof_right moved 0x29 -> 0x%02x", right_.addr);
            }
        }
        for (TofUnit* u : {&left_, &right_})
            if (u->enabled) init_tof(*u);
    }

    bool open_at(TofUnit& u, int addr) {
        std::string err;
        if (!u.dev.open(s_.tof_hw.i2c_bus, addr, &err)) {
            logf("tof", "%s: %s", u.name, err.c_str());
            return false;
        }
        return true;
    }

    bool init_tof(TofUnit& u) {
        std::string err;
        if (!u.dev.is_open() && !open_at(u, u.addr)) return false;
        u.dev.set_address(u.addr);
        u.chip = std::make_unique<Vl53l0x>(u.dev);
        if (!u.chip->init(true, &err)) {
            logf("tof", "%s (0x%02x) init failed: %s", u.name, u.addr, err.c_str());
            u.ok = false;
            return false;
        }
        if (!u.chip->set_timing_budget(static_cast<uint32_t>(s_.tof_hw.timing_budget_us)))
            logf("tof", "%s: timing budget %d us rejected, keeping %u us", u.name, s_.tof_hw.timing_budget_us,
                 u.chip->timing_budget());
        u.chip->start_continuous();
        u.use_int = false;
        if (s_.tof_hw.use_int_pin && u.int_pin >= 0) {
            // GPIO1 is open-drain, active low -> pull-up, falling edge = data ready.
            if (u.int_line.request_input_edges(s_.tof_hw.gpiochip, static_cast<unsigned>(u.int_pin),
                                               EdgeMode::Falling, Bias::PullUp, &err))
                u.use_int = true;
            else
                logf("tof", "%s: INT GPIO%d unavailable (%s), polling instead", u.name, u.int_pin, err.c_str());
        }
        u.ok = true;
        logf("tof", "%s ready at 0x%02x, budget %u us, %s", u.name, u.addr, u.chip->timing_budget(),
             u.use_int ? "INT pin" : "polling");
        return true;
    }

    // ---------------------------------------------------------------- ToF loop
    void tof_loop(TofUnit& u, Mailbox& mb) {
        int errors = 0, int_misses = 0;
        auto last_retry = std::chrono::steady_clock::now();
        std::vector<GpioEdge> edges;
        while (running_) {
            if (!u.ok) {
                mb.put(-1, mono_ns());
                if (std::chrono::steady_clock::now() - last_retry > std::chrono::seconds(2)) {
                    last_retry = std::chrono::steady_clock::now();
                    u.dev.close();
                    init_tof(u);  // retry at the configured address
                }
                sleep_ms(100);
                continue;
            }
            int64_t t = 0;
            if (u.use_int) {
                edges.clear();
                int n = u.int_line.wait_edges(100LL * 1000000LL, edges);  // 100 ms = 3 missed samples
                if (n > 0) {
                    t = edges.back().t_ns;  // kernel time the sample became ready
                    int_misses = 0;
                } else if (++int_misses >= 5) {
                    logf("tof", "%s: INT pin never fires, switching to I2C polling", u.name);
                    u.use_int = false;
                }
            }
            int mm = -1;
            bool ready = false;
            bool io_ok;
            if (u.use_int) {
                io_ok = u.chip->data_ready(ready) && (!ready || u.chip->read_result_mm(mm));
                if (io_ok && !ready) continue;  // edge without data (noise): wait again
            } else {
                io_ok = u.chip->read_range_mm(mm, 100);
                ready = io_ok;
            }
            if (t == 0) t = mono_ns();
            if (!io_ok) {
                if (++errors >= 5) {
                    logf("tof", "%s: 5 I2C errors in a row, re-initialising", u.name);
                    u.ok = false;
                    errors = 0;
                }
                mb.put(-1, t);
                continue;
            }
            errors = 0;
            // 8190/8191 (or anything >= out_of_range_mm) = nothing in range.
            if (mm >= s_.tof.out_of_range_mm || mm <= 0) mm = -1;
            mb.put(mm, t);
        }
    }

    // ------------------------------------------------------------- sonar loop
    void sonar_loop(Mailbox& mb) {
        const auto& hw = s_.sonar_hw;
        std::string err;
        GpioRequest trig, echo;
        if (!trig.request_outputs(hw.gpiochip, {static_cast<unsigned>(hw.trig)}, false, &err) ||
            !echo.request_input_edges(hw.gpiochip, static_cast<unsigned>(hw.echo), EdgeMode::Both, Bias::Disabled,
                                      &err)) {
            logf("sonar", "GPIO setup failed: %s (sonar disabled)", err.c_str());
            return;
        }
        logf("sonar", "HC-SR04 ready (TRIG GPIO%d, ECHO GPIO%d, every %d ms)", hw.trig, hw.echo, hw.ping_interval_ms);
        std::vector<GpioEdge> edges;
        auto next = std::chrono::steady_clock::now();
        while (running_) {
            next += std::chrono::milliseconds(hw.ping_interval_ms);
            std::this_thread::sleep_until(next);

            edges.clear();
            echo.wait_edges(0, edges);  // timeout 0 = just drain old events

            // 10 us trigger pulse. Busy-wait: sleeping for 10 us is unreliable.
            trig.set(hw.trig, true);
            int64_t t0 = mono_ns();
            while (mono_ns() - t0 < 10000) {
            }
            trig.set(hw.trig, false);
            int64_t t_trig = mono_ns();

            // Wait for rise then fall. The rise must come within 5 ms of the
            // trigger (normally ~0.5 ms); the fall within echo_timeout of the rise.
            int64_t rise = 0, fall = 0;
            int64_t deadline = t_trig + 5LL * 1000000LL;
            while (running_ && fall == 0) {
                int64_t remaining = deadline - mono_ns();
                if (remaining <= 0) break;
                edges.clear();
                int n = echo.wait_edges(remaining, edges);
                if (n < 0) break;
                for (const GpioEdge& e : edges) {
                    if (e.rising && rise == 0 && e.t_ns >= t_trig - 1000000) {
                        rise = e.t_ns;
                        deadline = rise + static_cast<int64_t>(hw.echo_timeout_ms) * 1000000LL;
                    } else if (!e.rising && rise != 0 && e.t_ns > rise) {
                        fall = e.t_ns;
                        break;
                    }
                }
            }
            int mm = sonar_reading_mm(fall ? fall - rise : 0, hw.min_mm, hw.max_mm, hw.echo_timeout_ms);
            mb.put(mm, fall ? fall : mono_ns());
        }
    }

    Settings s_;
    std::atomic<bool> running_{false};
    GpioRequest xshut_;
    TofUnit left_, right_;
    std::vector<std::thread> threads_;
};

}  // namespace

std::unique_ptr<SensorSource> make_real_sensors(const Settings& s) { return std::make_unique<RealSensors>(s); }

}  // namespace sw
