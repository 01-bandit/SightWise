// =============================================================================
// gpio.h - small wrapper over libgpiod v2 (the Linux GPIO character device)
//
// WHAT: GpioRequest claims one or more GPIO lines of a chip (/dev/gpiochip0)
//       either as outputs (XSHUT, TRIG) or as an edge-detecting input (ECHO,
//       ToF INT), and lets us set values or wait for edge events.
// WHY:  the old sysfs GPIO interface is deprecated and RPi.GPIO does not work on
//       new kernels. libgpiod v2 is the supported API on Raspberry Pi OS trixie.
//       Its key feature for us: EDGE EVENTS WITH KERNEL TIMESTAMPS. The kernel
//       records the time of the edge inside the interrupt handler, so the echo
//       pulse width we compute does not include the delay before our thread is
//       scheduled (which can be milliseconds under load). That is the difference
//       between +-1 mm and +-50 cm on an ultrasonic sensor.
// HOW:  this header does not include gpiod.h, so code using it compiles even on
//       a laptop without libgpiod. gpio.cpp has the real implementation when
//       HAVE_GPIOD is defined and stubs that return errors otherwise.
//       Offsets are BCM GPIO numbers (GPIO21 -> offset 21 on gpiochip0).
// =============================================================================
#pragma once

#include <cstdint>
#include <string>
#include <vector>

namespace sw {

struct GpioEdge {
    bool rising = false;
    int64_t t_ns = 0;     // kernel timestamp, CLOCK_MONOTONIC
    unsigned offset = 0;
};

enum class EdgeMode { Both, Falling, Rising };
enum class Bias { AsIs, PullUp, PullDown, Disabled };

class GpioRequest {
public:
    GpioRequest() = default;
    ~GpioRequest();
    GpioRequest(const GpioRequest&) = delete;
    GpioRequest& operator=(const GpioRequest&) = delete;

    static bool available();  // true when built with libgpiod

    bool request_outputs(const std::string& chip, const std::vector<unsigned>& offsets,
                         bool initial_high, std::string* error);
    bool request_input_edges(const std::string& chip, unsigned offset, EdgeMode mode, Bias bias,
                             std::string* error);
    bool set(unsigned offset, bool high);

    // Waits up to timeout_ns for edge events; appends them to `out`.
    // Returns -1 on error, 0 on timeout, otherwise the number of events read.
    int wait_edges(int64_t timeout_ns, std::vector<GpioEdge>& out);

    void release();

private:
    void* req_ = nullptr;  // gpiod_line_request*
    void* buf_ = nullptr;  // gpiod_edge_event_buffer*
};

}  // namespace sw
