// =============================================================================
// test_arbiter.cpp - unit tests for the audio priority rules (core/arbiter)
// =============================================================================
#include "arbiter.h"
#include "check.h"

using namespace sw;

namespace {
AudioItem make(int prio, double t, const char* label, int ttl = 1500) {
    AudioItem it;
    it.priority = prio;
    it.t_wall = t;
    it.ttl_ms = ttl;
    it.label = label;
    return it;
}
}  // namespace

TEST(p1_interrupts_playing_p2) {
    Arbiter a;
    double now = 1000.0;
    CHECK(a.submit(make(2, now, "info"), now) == SubmitResult::Queued);
    auto first = a.next(now);
    CHECK(first && first->label == "info");
    a.on_start(*first);
    CHECK(a.submit(make(1, now, "hazard"), now) == SubmitResult::Preempt);
    a.on_finish();  // player stopped the P2 item
    auto second = a.next(now);
    CHECK(second && second->label == "hazard");
}

TEST(p0_interrupts_p1_but_p2_does_not_interrupt_p1) {
    Arbiter a;
    double now = 5.0;
    a.on_start(make(1, now, "hazard"));
    CHECK(a.submit(make(2, now, "info"), now) == SubmitResult::Queued);
    CHECK(a.submit(make(0, now, "beep"), now) == SubmitResult::Preempt);
}

TEST(same_priority_queues_fifo) {
    Arbiter a;
    double now = 0;
    a.on_start(make(1, now, "playing"));
    CHECK(a.submit(make(1, now, "a"), now) == SubmitResult::Queued);  // not an interruption
    CHECK(a.submit(make(1, now, "b"), now) == SubmitResult::Queued);
    a.on_finish();
    CHECK(a.next(now)->label == "a");
    CHECK(a.next(now)->label == "b");
    CHECK(!a.next(now));
}

TEST(most_urgent_first) {
    Arbiter a;
    double now = 0;
    a.submit(make(2, now, "info"), now);
    a.submit(make(1, now, "hazard"), now);
    a.submit(make(0, now, "beep"), now);
    CHECK(a.next(now)->label == "beep");
    CHECK(a.next(now)->label == "hazard");
    CHECK(a.next(now)->label == "info");
}

TEST(stale_dropped_on_submit_and_on_dequeue) {
    Arbiter a;
    double now = 100.0;
    // sent 2 s ago with a 1.5 s ttl -> dropped immediately
    CHECK(a.submit(make(1, now - 2.0, "old"), now) == SubmitResult::DroppedStale);
    // fresh when submitted, but waits behind a long item until it is too old
    CHECK(a.submit(make(2, now, "waits"), now) == SubmitResult::Queued);
    CHECK(a.submit(make(2, now, "longer_ttl", 10000), now) == SubmitResult::Queued);
    int dropped = 0;
    auto it = a.next(now + 1.6, &dropped);
    CHECK_EQ(dropped, 1);
    CHECK(it && it->label == "longer_ttl");
}

TEST(ttl_zero_never_stale) {
    Arbiter a;
    CHECK(a.submit(make(2, 0.0, "forever", 0), 1e6) == SubmitResult::Queued);
}

TEST(mute_drops_p1_p2_never_p0) {
    Arbiter a;
    double now = 0;
    a.submit(make(2, now, "queued_info"), now);
    a.on_start(make(1, now, "playing_hazard"));
    CHECK(a.set_muted(true));  // playing P1 must be stopped
    CHECK_EQ(static_cast<int>(a.queued(2)), 0);  // queue cleared
    CHECK(a.submit(make(1, now, "h"), now) == SubmitResult::DroppedMuted);
    CHECK(a.submit(make(2, now, "i"), now) == SubmitResult::DroppedMuted);
    CHECK(a.submit(make(0, now, "beep"), now) == SubmitResult::Preempt);  // P0 still plays
    a.on_finish();
    CHECK(a.next(now)->label == "beep");
    a.set_muted(false);
    CHECK(a.submit(make(2, now, "i2"), now) == SubmitResult::Queued);
}

TEST(mute_while_beeping_does_not_stop_beep) {
    Arbiter a;
    a.on_start(make(0, 0, "beep"));
    CHECK(!a.set_muted(true));
}

TEST_MAIN()
