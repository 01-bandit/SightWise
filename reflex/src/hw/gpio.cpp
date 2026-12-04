// =============================================================================
// gpio.cpp - libgpiod v2 implementation of GpioRequest (see gpio.h)
//
// libgpiod v2 request flow (the same for outputs and inputs):
//   chip = gpiod_chip_open("/dev/gpiochip0")
//   settings  = direction, initial value / edge detection, bias, event clock
//   line_cfg  = "apply these settings to these offsets"
//   req_cfg   = consumer name (shows up in `gpioinfo` as "sw-reflex")
//   request   = gpiod_chip_request_lines(chip, req_cfg, line_cfg)
// The chip handle can be closed right after the request; the request keeps the
// lines until it is released (or the process exits).
// =============================================================================
#include "gpio.h"

#ifdef HAVE_GPIOD
#include <gpiod.h>
#endif

#include <cerrno>
#include <cstring>

namespace sw {

#ifdef HAVE_GPIOD

namespace {

gpiod_line_request* to_req(void* p) { return static_cast<gpiod_line_request*>(p); }

// Builds and submits one request. `configure` fills in the line settings.
template <typename F>
gpiod_line_request* make_request(const std::string& chip_path, const std::vector<unsigned>& offsets,
                                 F configure, std::string* error) {
    gpiod_chip* chip = gpiod_chip_open(chip_path.c_str());
    if (!chip) {
        if (error) *error = "gpiod_chip_open " + chip_path + ": " + std::strerror(errno);
        return nullptr;
    }
    gpiod_line_settings* settings = gpiod_line_settings_new();
    gpiod_line_config* line_cfg = gpiod_line_config_new();
    gpiod_request_config* req_cfg = gpiod_request_config_new();
    gpiod_line_request* req = nullptr;
    if (settings && line_cfg && req_cfg) {
        configure(settings);
        gpiod_request_config_set_consumer(req_cfg, "sw-reflex");
        if (gpiod_line_config_add_line_settings(line_cfg, offsets.data(), offsets.size(), settings) == 0)
            req = gpiod_chip_request_lines(chip, req_cfg, line_cfg);
    }
    if (!req && error) *error = "gpiod request on " + chip_path + " failed: " + std::strerror(errno);
    if (req_cfg) gpiod_request_config_free(req_cfg);
    if (line_cfg) gpiod_line_config_free(line_cfg);
    if (settings) gpiod_line_settings_free(settings);
    gpiod_chip_close(chip);
    return req;
}

}  // namespace

bool GpioRequest::available() { return true; }

GpioRequest::~GpioRequest() { release(); }

void GpioRequest::release() {
    if (buf_) gpiod_edge_event_buffer_free(static_cast<gpiod_edge_event_buffer*>(buf_));
    if (req_) gpiod_line_request_release(to_req(req_));
    buf_ = nullptr;
    req_ = nullptr;
}

bool GpioRequest::request_outputs(const std::string& chip, const std::vector<unsigned>& offsets,
                                  bool initial_high, std::string* error) {
    release();
    req_ = make_request(chip, offsets, [&](gpiod_line_settings* s) {
        gpiod_line_settings_set_direction(s, GPIOD_LINE_DIRECTION_OUTPUT);
        gpiod_line_settings_set_output_value(s, initial_high ? GPIOD_LINE_VALUE_ACTIVE : GPIOD_LINE_VALUE_INACTIVE);
    }, error);
    return req_ != nullptr;
}

bool GpioRequest::request_input_edges(const std::string& chip, unsigned offset, EdgeMode mode, Bias bias,
                                      std::string* error) {
    release();
    req_ = make_request(chip, {offset}, [&](gpiod_line_settings* s) {
        gpiod_line_settings_set_direction(s, GPIOD_LINE_DIRECTION_INPUT);
        gpiod_line_settings_set_edge_detection(
            s, mode == EdgeMode::Both ? GPIOD_LINE_EDGE_BOTH
                                      : (mode == EdgeMode::Falling ? GPIOD_LINE_EDGE_FALLING : GPIOD_LINE_EDGE_RISING));
        if (bias == Bias::PullUp) gpiod_line_settings_set_bias(s, GPIOD_LINE_BIAS_PULL_UP);
        else if (bias == Bias::PullDown) gpiod_line_settings_set_bias(s, GPIOD_LINE_BIAS_PULL_DOWN);
        else if (bias == Bias::Disabled) gpiod_line_settings_set_bias(s, GPIOD_LINE_BIAS_DISABLED);
        // Timestamp edges with CLOCK_MONOTONIC (also the default) so they can be
        // compared with sw::mono_ns().
        gpiod_line_settings_set_event_clock(s, GPIOD_LINE_CLOCK_MONOTONIC);
    }, error);
    if (!req_) return false;
    buf_ = gpiod_edge_event_buffer_new(16);  // up to 16 events per read
    return buf_ != nullptr;
}

bool GpioRequest::set(unsigned offset, bool high) {
    if (!req_) return false;
    return gpiod_line_request_set_value(to_req(req_), offset,
                                        high ? GPIOD_LINE_VALUE_ACTIVE : GPIOD_LINE_VALUE_INACTIVE) == 0;
}

int GpioRequest::wait_edges(int64_t timeout_ns, std::vector<GpioEdge>& out) {
    if (!req_ || !buf_) return -1;
    // Blocks in poll() inside the kernel until an edge arrives or time runs out.
    int ret = gpiod_line_request_wait_edge_events(to_req(req_), timeout_ns);
    if (ret <= 0) return ret;  // 0 = timeout, -1 = error
    auto* buf = static_cast<gpiod_edge_event_buffer*>(buf_);
    int n = gpiod_line_request_read_edge_events(to_req(req_), buf, 16);
    for (int i = 0; i < n; ++i) {
        gpiod_edge_event* ev = gpiod_edge_event_buffer_get_event(buf, static_cast<unsigned long>(i));
        GpioEdge e;
        e.rising = gpiod_edge_event_get_event_type(ev) == GPIOD_EDGE_EVENT_RISING_EDGE;
        e.t_ns = static_cast<int64_t>(gpiod_edge_event_get_timestamp_ns(ev));
        e.offset = gpiod_edge_event_get_line_offset(ev);
        out.push_back(e);
    }
    return n;
}

#else  // !HAVE_GPIOD: stubs so the rest of the program still links

bool GpioRequest::available() { return false; }
GpioRequest::~GpioRequest() = default;
void GpioRequest::release() {}
bool GpioRequest::request_outputs(const std::string&, const std::vector<unsigned>&, bool, std::string* error) {
    if (error) *error = "built without libgpiod";
    return false;
}
bool GpioRequest::request_input_edges(const std::string&, unsigned, EdgeMode, Bias, std::string* error) {
    if (error) *error = "built without libgpiod";
    return false;
}
bool GpioRequest::set(unsigned, bool) { return false; }
int GpioRequest::wait_edges(int64_t, std::vector<GpioEdge>&) { return -1; }

#endif

}  // namespace sw
