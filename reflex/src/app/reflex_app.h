// =============================================================================
// reflex_app.h - wires sensors, logic, audio and IPC together
//
// WHAT: ReflexApp owns every part of the running program:
//
//   sensor threads --(mailboxes)--> LOGIC THREAD --submit()--> AudioPlayer --> ALSA
//      (3 threads)                   |  ToF beep policy x2        (arbiter)
//                                    |  floor detector
//                                    +--publish()--> Ipc PUB ---------> Python
//   Python --> Ipc PULL --(IPC thread)--> alerts / mute / recalibrate / ping
//
// WHY:  one place that shows the whole data flow; the parts themselves are
//       small and tested on their own.
// THREADS: 3 sensor threads, 1 logic thread, 1 audio thread, 1 IPC thread.
//       None of them waits on another except through mailboxes/queues.
// =============================================================================
#pragma once

#include <atomic>
#include <map>
#include <memory>
#include <mutex>
#include <string>
#include <thread>

#include "../core/config.h"
#include "../core/latency.h"
#include "../core/pcm.h"
#include "../core/sensor_log.h"
#include "../hw/ipc.h"
#include "../hw/sensors.h"
#include "audio_player.h"

namespace sw {

class ReflexApp {
public:
    ReflexApp(const Settings& s, std::unique_ptr<SensorSource> sensors, std::unique_ptr<AudioPlayer> audio,
              std::unique_ptr<Ipc> ipc, bool log_latency);
    ~ReflexApp();

    bool start(std::string* error);
    void stop();
    const LatencyLog& latency() const { return latency_; }

private:
    void logic_loop();
    void on_command(const std::string& text);
    PcmPtr get_clip(const std::string& id);
    void beep(PcmPtr pcm, const char* sensor, int mm, int64_t sensor_t_ns);

    Settings s_;
    SensorHub hub_;
    std::unique_ptr<SensorSource> sensors_;
    std::unique_ptr<AudioPlayer> audio_;
    std::unique_ptr<Ipc> ipc_;
    bool log_latency_;
    LatencyLog latency_;
    SensorLog sensor_log_;   // only the logic thread writes to it

    PcmPtr beep_left_, beep_right_, beep_drop_, beep_obstacle_;
    std::mutex clip_mutex_;
    std::map<std::string, PcmPtr> clip_cache_;

    std::atomic<bool> running_{false};
    std::atomic<bool> recalibrate_{false};
    std::atomic<bool> beeps_on_{true};   // "safety off" turns range-sensor beeps off (never at start-up)
    std::thread logic_thread_;
};

}  // namespace sw
