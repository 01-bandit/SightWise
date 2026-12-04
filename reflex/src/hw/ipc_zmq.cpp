// =============================================================================
// ipc_zmq.cpp - ZeroMQ implementation of Ipc, plus the no-IPC fallback
//
// THREADING: a ZeroMQ socket must not be used by two threads at the same time.
//   * The PULL (command) socket is used only by our own receive thread.
//   * The PUB (event) socket is written from several threads (logic thread,
//     receive thread for pongs), so every send is done under a mutex. The
//     mutex also acts as the full memory barrier ZeroMQ asks for when a socket
//     moves between threads.
// NON-BLOCKING: events are sent with ZMQ_DONTWAIT. A PUB socket never blocks
//   anyway (it drops messages for subscribers that are too slow), so a stuck
//   Python process can never stall a sensor or a beep.
// RECEIVE LOOP: zmq_poll() waits up to 100 ms for a command, so the thread
//   notices stop() within 100 ms without burning CPU.
// =============================================================================
#include "ipc.h"

#ifdef HAVE_ZMQ
#include <zmq.h>
#endif

#include <atomic>
#include <cerrno>
#include <mutex>
#include <thread>

#include "../core/log.h"

namespace sw {

#ifdef HAVE_ZMQ

bool zmq_available() { return true; }

namespace {

class ZmqIpc : public Ipc {
public:
    ZmqIpc(std::string cmd, std::string evt) : cmd_ep_(std::move(cmd)), evt_ep_(std::move(evt)) {}
    ~ZmqIpc() override { stop(); }

    bool start(CommandHandler on_command, std::string* error) override {
        handler_ = std::move(on_command);
        ctx_ = zmq_ctx_new();
        pull_ = zmq_socket(ctx_, ZMQ_PULL);
        pub_ = zmq_socket(ctx_, ZMQ_PUB);
        int linger = 0;  // on close, drop unsent messages instead of waiting
        zmq_setsockopt(pull_, ZMQ_LINGER, &linger, sizeof linger);
        zmq_setsockopt(pub_, ZMQ_LINGER, &linger, sizeof linger);
        // binding ipc:// creates the socket file; libzmq removes a stale file
        // left behind by a crashed previous run.
        if (zmq_bind(pull_, cmd_ep_.c_str()) != 0 || zmq_bind(pub_, evt_ep_.c_str()) != 0) {
            if (error) *error = std::string("zmq_bind failed: ") + zmq_strerror(zmq_errno());
            close_all();
            return false;
        }
        running_ = true;
        thread_ = std::thread([this] { recv_loop(); });
        return true;
    }

    void publish(const std::string& json) override {
        std::lock_guard<std::mutex> lock(pub_mutex_);
        if (pub_) zmq_send(pub_, json.data(), json.size(), ZMQ_DONTWAIT);
    }

    void stop() override {
        running_ = false;
        if (thread_.joinable()) thread_.join();
        close_all();
    }

    std::string describe() const override { return "zmq cmd=" + cmd_ep_ + " evt=" + evt_ep_; }

private:
    void recv_loop() {
        while (running_) {
            zmq_pollitem_t item{pull_, 0, ZMQ_POLLIN, 0};
            int rc = zmq_poll(&item, 1, 100);  // ms
            if (rc <= 0 || !(item.revents & ZMQ_POLLIN)) continue;
            zmq_msg_t msg;
            zmq_msg_init(&msg);
            if (zmq_msg_recv(&msg, pull_, ZMQ_DONTWAIT) >= 0) {
                std::string text(static_cast<const char*>(zmq_msg_data(&msg)), zmq_msg_size(&msg));
                if (handler_) handler_(text);
            }
            zmq_msg_close(&msg);
        }
    }

    void close_all() {
        std::lock_guard<std::mutex> lock(pub_mutex_);
        if (pull_) zmq_close(pull_);
        if (pub_) zmq_close(pub_);
        if (ctx_) zmq_ctx_term(ctx_);
        pull_ = pub_ = ctx_ = nullptr;
    }

    std::string cmd_ep_, evt_ep_;
    CommandHandler handler_;
    void* ctx_ = nullptr;
    void* pull_ = nullptr;
    void* pub_ = nullptr;
    std::mutex pub_mutex_;
    std::atomic<bool> running_{false};
    std::thread thread_;
};

}  // namespace

std::unique_ptr<Ipc> make_zmq_ipc(const std::string& cmd_endpoint, const std::string& evt_endpoint) {
    return std::make_unique<ZmqIpc>(cmd_endpoint, evt_endpoint);
}

#else

bool zmq_available() { return false; }
std::unique_ptr<Ipc> make_zmq_ipc(const std::string&, const std::string&) { return nullptr; }

#endif

namespace {

class NullIpc : public Ipc {
public:
    bool start(CommandHandler, std::string*) override { return true; }
    void publish(const std::string&) override {}
    void stop() override {}
    std::string describe() const override { return "none (events dropped, no commands)"; }
};

}  // namespace

std::unique_ptr<Ipc> make_null_ipc() { return std::make_unique<NullIpc>(); }

}  // namespace sw
