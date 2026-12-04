// =============================================================================
// sensors.h - where range readings come from: real hardware or a fake script
//
// WHAT: SensorHub = the three latest-value mailboxes (tof_left, tof_right, sonar)
//       plus the shared doorbell. SensorSource = something that starts one
//       thread per sensor and keeps posting readings into the hub.
//       make_real_sensors(): VL53L0X x2 on I2C + HC-SR04 on GPIO (sensors_real.cpp)
//       make_fake_sensors(): scripted timeline, same threads/rates (sensors_fake.cpp)
// WHY:  the rest of sw-reflex (logic thread, arbiter, IPC) cannot tell real from
//       fake - it only reads mailboxes. So everything except the two hardware
//       drivers is exercised on the laptop before the Pi comes back.
// =============================================================================
#pragma once

#include <memory>
#include <string>

#include "../core/config.h"
#include "../core/mailbox.h"
#include "../core/scenario.h"

namespace sw {

struct SensorHub {
    Notifier notifier;
    Mailbox tof_left{&notifier};
    Mailbox tof_right{&notifier};
    Mailbox sonar{&notifier};
};

class SensorSource {
public:
    virtual ~SensorSource() = default;
    virtual bool start(SensorHub& hub, std::string* error) = 0;
    virtual void stop() = 0;
    virtual std::string name() const = 0;
};

std::unique_ptr<SensorSource> make_real_sensors(const Settings& s);
std::unique_ptr<SensorSource> make_fake_sensors(const Scenario& scenario, const Settings& s);

}  // namespace sw
