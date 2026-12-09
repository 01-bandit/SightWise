// =============================================================================
// test_protocol.cpp - unit tests for JSON parsing and the IPC protocol
// =============================================================================
#include "check.h"
#include "json.h"
#include "protocol.h"

using namespace sw;

TEST(json_parses_nested_and_escapes) {
    json::Value v;
    std::string err;
    CHECK(json::parse(R"( {"a": [1, -2.5e3, true, null], "s": "x\"y\\n\u00e9\ud83d\ude00", "o": {}} )", v, &err));
    CHECK(v.is_object());
    const json::Value* a = v.get("a");
    CHECK(a && a->is_array() && a->arr.size() == 4);
    CHECK(a->arr[1].num == -2500.0);
    CHECK(a->arr[2].is_bool() && a->arr[2].b);
    CHECK(a->arr[3].is_null());
    CHECK(v.get("s")->str == "x\"y\\n\xc3\xa9\xf0\x9f\x98\x80");  // é and 😀 as UTF-8
    CHECK(v.get("o")->is_object());
}

TEST(json_rejects_bad_input) {
    json::Value v;
    for (const char* bad : {"", "{", "{\"a\":}", "[1,]", "{\"a\":1} x", "01", "\"abc", "tru", "{'a':1}",
                            "\"\\ud800\""}) {
        bool ok = json::parse(bad, v, nullptr);
        CHECK(!ok);
        if (ok) std::printf("    accepted: %s\n", bad);
    }
    std::string deep(100, '[');
    CHECK(!json::parse(deep, v, nullptr));
}

TEST(json_quote_roundtrip) {
    std::string s = "tab\t \"q\" back\\ nl\n ctl\x01";
    json::Value v;
    CHECK(json::parse(json::quote(s), v, nullptr));
    CHECK(v.str == s);
}

TEST(alert_clip_parsed) {
    Command c = parse_command(R"({"type":"alert","priority":1,"clip":"car_left","ttl_ms":1200,"t":1764850000.25})");
    CHECK(c.type == CmdType::Alert);
    CHECK_EQ(c.priority, 1);
    CHECK(c.clip == "car_left");
    CHECK(c.wav.empty());
    CHECK_EQ(c.ttl_ms, 1200);
    CHECK(c.t == 1764850000.25);
}

TEST(alert_wav_and_default_ttl) {
    Command c = parse_command(R"({"type":"alert","priority":2,"wav":"/tmp/tts.wav"})", 1500);
    CHECK(c.type == CmdType::Alert);
    CHECK(c.wav == "/tmp/tts.wav");
    CHECK_EQ(c.ttl_ms, 1500);
    CHECK(c.t == 0.0);
}

TEST(alert_validation) {
    const char* bad[] = {
        R"({"type":"alert","priority":0,"clip":"x"})",           // P0 is internal only
        R"({"type":"alert","priority":3,"clip":"x"})",
        R"({"type":"alert","priority":1.5,"clip":"x"})",
        R"({"type":"alert","priority":1})",                      // neither clip nor wav
        R"({"type":"alert","priority":1,"clip":"x","wav":"/a.wav"})",  // both
        R"({"type":"alert","priority":1,"clip":"../etc/passwd"})",
        R"({"type":"alert","priority":1,"clip":"/abs"})",
        R"({"type":"alert","priority":1,"wav":"relative.wav"})",
        R"({"type":"alert","priority":1,"clip":"x","ttl_ms":-5})",
        R"({"type":"alert","priority":"1","clip":"x"})",
    };
    for (const char* b : bad) {
        Command c = parse_command(b);
        CHECK(c.type == CmdType::Invalid);
        if (c.type != CmdType::Invalid) std::printf("    accepted: %s\n", b);
    }
    CHECK(parse_command(R"({"type":"alert","priority":1,"clip":"en/car_left","wav":null})").type == CmdType::Alert);
}

TEST(beeps_on_off) {
    Command b = parse_command(R"({"type":"beeps","on":false})");
    CHECK(b.type == CmdType::Beeps && !b.beeps_on);
    CHECK(parse_command(R"({"type":"beeps","on":true})").beeps_on);
    CHECK(parse_command(R"({"type":"beeps"})").type == CmdType::Invalid);
    CHECK(parse_command(R"({"type":"beeps","on":"no"})").type == CmdType::Invalid);
}

TEST(mute_recalibrate_ping) {
    Command m = parse_command(R"({"type":"mute","on":true})");
    CHECK(m.type == CmdType::Mute && m.mute_on);
    CHECK(parse_command(R"({"type":"mute","on":false})").mute_on == false);
    CHECK(parse_command(R"({"type":"mute","on":1})").type == CmdType::Invalid);
    CHECK(parse_command(R"({"type":"recalibrate"})").type == CmdType::Recalibrate);
    Command p = parse_command(R"({"type":"ping","id":42})");
    CHECK(p.type == CmdType::Ping && p.id == 42);
    CHECK(parse_command(R"({"type":"ping"})").type == CmdType::Invalid);
    CHECK(parse_command(R"({"type":"dance"})").type == CmdType::Invalid);
    CHECK(parse_command(R"([1,2])").type == CmdType::Invalid);
    CHECK(parse_command("not json").type == CmdType::Invalid);
}

TEST(events_are_valid_json_with_expected_fields) {
    json::Value v;
    CHECK(json::parse(range_event("tof_left", 432, 1764850000.123456), v, nullptr));
    CHECK(v.get("type")->str == "range" && v.get("sensor")->str == "tof_left");
    CHECK(v.get("mm")->num == 432);
    CHECK(v.get("t")->num > 1764850000.12 && v.get("t")->num < 1764850000.13);

    CHECK(json::parse(range_event("sonar", std::nullopt, 1.0), v, nullptr));
    CHECK(v.get("mm")->is_null());

    CHECK(json::parse(floor_event("drop", 2400, 262, 2.0), v, nullptr));
    CHECK(v.get("state")->str == "drop" && v.get("baseline_mm")->num == 2400 && v.get("delta_mm")->num == 262);
    CHECK(json::parse(floor_event("unknown", std::nullopt, std::nullopt, 2.0), v, nullptr));
    CHECK(v.get("baseline_mm")->is_null() && v.get("delta_mm")->is_null());
    CHECK(json::parse(floor_event("obstacle", 2400, -250, 2.0), v, nullptr));
    CHECK(v.get("delta_mm")->num == -250);

    CHECK(json::parse(beep_event("tof_right", 410, 3.0), v, nullptr));
    CHECK(v.get("type")->str == "beep" && v.get("sensor")->str == "tof_right");

    CHECK(json::parse(pong_event(7, 4.0), v, nullptr));
    CHECK(v.get("type")->str == "pong" && v.get("id")->num == 7);
}

TEST_MAIN()
