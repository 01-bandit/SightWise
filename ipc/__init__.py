"""SightWise IPC package: Python side of the sw-reflex protocol.

sw-reflex (C++, reflex/) owns the range sensors and the audio output. Python
talks to it over ZeroMQ:

    protocol.py      message builders and validators (the JSON contract)
    reflex_client.py ReflexClient: send alerts / mute / recalibrate / ping,
                     receive range / floor / beep events in a background thread

Import what you need explicitly (`from ipc.reflex_client import ReflexClient`).
This file deliberately imports nothing, so `ipc.protocol` stays usable even on
a machine without pyzmq installed.

The C++ half of the same contract is reflex/src/core/protocol.{h,cpp}; the two
must change together.
"""
