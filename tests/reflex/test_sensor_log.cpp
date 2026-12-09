// =============================================================================
// test_sensor_log.cpp - unit tests for the per-sensor CSV logs (core/sensor_log)
// Uses a fresh temp folder; no hardware.
// =============================================================================
#include <dirent.h>
#include <sys/stat.h>
#include <unistd.h>

#include <cstdlib>
#include <fstream>
#include <sstream>
#include <string>

#include "check.h"
#include "sensor_log.h"

using namespace sw;

namespace {
std::string temp_dir() {
    char tmpl[] = "/tmp/sw_log_test_XXXXXX";
    return mkdtemp(tmpl);
}
std::string slurp(const std::string& path) {
    std::ifstream f(path);
    std::stringstream ss;
    ss << f.rdbuf();
    return ss.str();
}
bool exists(const std::string& p) {
    struct stat st{};
    return ::stat(p.c_str(), &st) == 0;
}
}  // namespace

TEST(run_dir_name_pattern) {
    CHECK(is_run_dir_name("2026-12-09_17-30-05"));
    CHECK(!is_run_dir_name("current"));
    CHECK(!is_run_dir_name("2026-12-09 17-30-05"));
    CHECK(!is_run_dir_name("2026-12-09_17-30-0"));
    CHECK(!is_run_dir_name("notes_17-30-05abcd"));
}

TEST(writes_three_csvs_with_header_and_empty_cells) {
    LogParams p;
    p.dir = temp_dir();
    p.min_free_mb = 0;
    SensorLog log(p);
    std::string err;
    CHECK(log.open(&err, "2026-12-09_10-00-00"));
    log.write(SensorLog::TofLeft, 100.5, 412, 405, true, false, 0);
    log.write(SensorLog::TofLeft, 100.6, -1, -1, false, false, 10);   // no echo -> empty cells
    log.write(SensorLog::Sonar, 100.7, 950, 960, true, true, 20);
    log.close();
    std::string run = p.dir + "/2026-12-09_10-00-00";
    CHECK(slurp(run + "/tof_left.csv") == std::string("t_wall,raw_mm,median_mm,close,beep\n100.500,412,405,1,0\n100.600,,,0,0\n"));
    CHECK(slurp(run + "/sonar.csv") == std::string("t_wall,raw_mm,median_mm,close,beep\n100.700,950,960,1,1\n"));
    CHECK(slurp(run + "/tof_right.csv") == std::string("t_wall,raw_mm,median_mm,close,beep\n"));
    CHECK_EQ(log.rows(), 3L);
}

TEST(current_link_points_to_newest_run) {
    LogParams p;
    p.dir = temp_dir();
    p.min_free_mb = 0;
    { SensorLog a(p); CHECK(a.open(nullptr, "2026-12-09_10-00-00")); }
    { SensorLog b(p); CHECK(b.open(nullptr, "2026-12-09_11-00-00")); }
    char buf[64] = {};
    ssize_t n = ::readlink((p.dir + "/current").c_str(), buf, sizeof buf - 1);
    CHECK(n > 0);
    CHECK(std::string(buf) == std::string("2026-12-09_11-00-00"));
}

TEST(keeps_only_newest_runs_and_ignores_other_folders) {
    LogParams p;
    p.dir = temp_dir();
    p.min_free_mb = 0;
    p.keep_runs = 2;
    ::mkdir((p.dir + "/my_notes").c_str(), 0755);   // not a run folder: must survive
    const char* names[] = {"2026-12-09_10-00-00", "2026-12-09_11-00-00", "2026-12-09_12-00-00"};
    for (const char* n : names) {
        SensorLog l(p);
        CHECK(l.open(nullptr, n));
    }
    // a frames/ folder inside a run is removed together with the run
    CHECK(!exists(p.dir + "/2026-12-09_10-00-00"));
    CHECK(exists(p.dir + "/2026-12-09_11-00-00/sonar.csv"));
    CHECK(exists(p.dir + "/2026-12-09_12-00-00/sonar.csv"));
    CHECK(exists(p.dir + "/my_notes"));
}

TEST(prune_removes_frames_subfolder) {
    LogParams p;
    p.dir = temp_dir();
    p.min_free_mb = 0;
    p.keep_runs = 1;
    { SensorLog a(p); CHECK(a.open(nullptr, "2026-12-09_10-00-00")); }
    std::string frames = p.dir + "/2026-12-09_10-00-00/frames";
    ::mkdir(frames.c_str(), 0755);
    std::ofstream(frames + "/1796830245.123.jpg") << "x";
    { SensorLog b(p); CHECK(b.open(nullptr, "2026-12-09_11-00-00")); }
    CHECK(!exists(p.dir + "/2026-12-09_10-00-00"));
}

TEST(refuses_to_start_when_card_is_full) {
    LogParams p;
    p.dir = temp_dir();
    p.min_free_mb = 1 << 30;   // 1 PB free required: impossible
    SensorLog log(p);
    std::string err;
    CHECK(!log.open(&err, "2026-12-09_10-00-00"));
    CHECK(!log.active());
    CHECK(err.find("MB free") != std::string::npos);
    log.write(SensorLog::Sonar, 1.0, 100, 100, true, true, 0);   // must be a harmless no-op
    CHECK_EQ(log.rows(), 0L);
}

TEST(disabled_does_nothing) {
    LogParams p;
    p.dir = temp_dir();
    p.enabled = false;
    SensorLog log(p);
    CHECK(!log.open(nullptr, "2026-12-09_10-00-00"));
    CHECK(!exists(p.dir + "/2026-12-09_10-00-00"));
}

TEST_MAIN()
