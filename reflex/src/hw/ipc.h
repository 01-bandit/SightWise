// =============================================================================
// ipc.h - the transport between sw-reflex and the Python program
//
// WHAT: Ipc receives command strings (calls on_command for each) and publishes
//       event strings. make_zmq_ipc() = ZeroMQ (ipc_zmq.cpp, HAVE_ZMQ);
//       make_null_ipc() = no IPC (events are dropped, no commands arrive).
// WHY:  two separate processes (C++ reflex, Python perception/voice) need a
//       fast local message channel. ZeroMQ over ipc:// (a Unix domain socket)
//       costs well under a millisecond per message and handles reconnects: either
//       side can restart without the other one noticing more than a gap.
//   Socket patterns:
//     PUSH/PULL for commands - Python pushes, reflex pulls; messages queue up
//       in order and nothing is lost while both are running.
//     PUB/SUB for events - reflex publishes, any number of subscribers listen;
//       a slow or absent subscriber never blocks reflex (PUB drops instead).
//   reflex BINDS both sockets (it is the long-lived service); Python CONNECTS.
// =============================================================================
#pragma once

#include <functional>
#include <memory>
#include <string>

namespace sw {

class Ipc {
public:
    using CommandHandler = std::function<void(const std::string&)>;
    virtual ~Ipc() = default;
    virtual bool start(CommandHandler on_command, std::string* error) = 0;
    virtual void publish(const std::string& json) = 0;  // thread-safe, never blocks
    virtual void stop() = 0;
    virtual std::string describe() const = 0;
};

// Returns nullptr when built without libzmq.
std::unique_ptr<Ipc> make_zmq_ipc(const std::string& cmd_endpoint, const std::string& evt_endpoint);
std::unique_ptr<Ipc> make_null_ipc();
bool zmq_available();

}  // namespace sw
