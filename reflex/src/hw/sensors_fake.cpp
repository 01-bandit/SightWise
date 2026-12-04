// =============================================================================
// sensors_fake.cpp - simulated sensors for --fake mode
//
// WHAT: three threads (tof_left, tof_right, sonar) that post readings from a
//       Scenario timeline at the real rates (ToF ~30 Hz, sonar every 66 ms),
//       with a little noise and occasional lost sonar pings.
// WHY:  lets us run the WHOLE program - logic, arbiter, audio, IPC to Python -
//       on the laptop with the same threading as on the Pi.
// HOW:  noise comes from a fixed-seed random generator, so every run produces
//       the same sequence (reproducible logs). The readings are stamped with
//       mono_ns() at the time they are "taken", just like the real drivers.
// =============================================================================
#include <atomic>
#include <chrono>
#include <random>
#include <thread>
#include <vector>

#include "../core/clock.h"
#include "../core/log.h"
#include "sensors.h"

namespace sw {

namespace {

class FakeSensors : public SensorSource {
public:
    FakeSensors(const Scenario& sc, const Settings& s) : sc_(sc), s_(s) {}
    ~FakeSensors() override { stop(); }

    std::string name() const override { return "fake"; }

    bool start(SensorHub& hub, std::string*) override {
        running_ = true;
        t0_ = mono_ns();
        int tof_period_ms = static_cast<int>(1000.0 / (s_.tof_hw.rate_hz > 0 ? s_.tof_hw.rate_hz : 30.0));
        threads_.emplace_back([this, &hub, tof_period_ms] { loop("tof_left", hub.tof_left, tof_period_ms, 8, 0.0, 1); });
        threads_.emplace_back([this, &hub, tof_period_ms] { loop("tof_right", hub.tof_right, tof_period_ms, 8, 0.0, 2); });
        threads_.emplace_back([this, &hub] { loop("sonar", hub.sonar, s_.sonar_hw.ping_interval_ms, 10, 0.02, 3); });
        logf("fake", "simulated sensors running (scenario loops every %.1f s)", sc_.loop_s());
        return true;
    }

    void stop() override {
        running_ = false;
        for (auto& t : threads_)
            if (t.joinable()) t.join();
        threads_.clear();
    }

private:
    // noise_mm: readings get +-noise_mm uniform noise; dropout: chance of "none".
    void loop(const char* sensor, Mailbox& mb, int period_ms, int noise_mm, double dropout, unsigned seed) {
        std::mt19937 rng(seed);
        std::uniform_int_distribution<int> noise(-noise_mm, noise_mm);
        std::uniform_real_distribution<double> coin(0.0, 1.0);
        auto next = std::chrono::steady_clock::now();
        while (running_) {
            next += std::chrono::milliseconds(period_ms);
            std::this_thread::sleep_until(next);
            int64_t now = mono_ns();
            double t = static_cast<double>(now - t0_) * 1e-9;
            int mm = sc_.value_at(sensor, t);
            if (mm >= 0) mm += noise(rng);
            if (mm >= 0 && coin(rng) < dropout) mm = -1;  // a lost ping
            mb.put(mm, now);
        }
    }

    Scenario sc_;
    Settings s_;
    std::atomic<bool> running_{false};
    int64_t t0_ = 0;
    std::vector<std::thread> threads_;
};

}  // namespace

std::unique_ptr<SensorSource> make_fake_sensors(const Scenario& scenario, const Settings& s) {
    return std::make_unique<FakeSensors>(scenario, s);
}

}  // namespace sw
