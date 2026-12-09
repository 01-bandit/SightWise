// =============================================================================
// sensor_log.h - one CSV file per range sensor, for tuning the beep thresholds
//
// WHAT: SensorLog writes every reading of the three range sensors to
//         <dir>/<YYYY-MM-DD_HH-MM-SS>/tof_left.csv, tof_right.csv, sonar.csv
//       one row per reading:
//         t_wall,raw_mm,median_mm,close,beep
//         1796830245.123,412,405,1,0
//       t_wall    = Unix time in seconds (same clock as the camera frame names)
//       raw_mm    = what the sensor measured; empty = no echo / out of range
//       median_mm = the filtered value the beep rule looks at; empty = nothing in range
//       close     = 1 if median_mm is under the sensor's close_mm threshold
//       beep      = 1 if this reading triggered a beep
//       <dir>/current is a symlink to the newest run, so sw-main can put its
//       camera frames in the same folder (<dir>/current/frames/).
// WHY:  the beep thresholds (close_mm, confirm, cooldown) were picked on paper.
//       With a log of what each sensor really saw - plus frames showing what the
//       wearer was looking at - they can be tuned from data.
// DISK: ~80 rows/s (2 x 30 Hz ToF + 15 Hz sonar), ~35 bytes each = ~10 MB/hour.
//       Rows are buffered and flushed to the card once per second (not per row,
//       which would wear the SD card). Only the newest keep_runs folders are kept,
//       and logging pauses while the card has less than min_free_mb free.
// THREADS: only the logic thread calls write(); no locking needed.
// =============================================================================
#pragma once

#include <cstdint>
#include <cstdio>
#include <string>

namespace sw {

struct LogParams {
    bool enabled = true;
    std::string dir = "logs";   // relative to the working directory (/home/bandit/sightwise)
    int keep_runs = 20;         // older run folders are deleted at start-up
    int min_free_mb = 2048;     // stop writing below this much free space
};

class SensorLog {
public:
    enum Sensor { TofLeft = 0, TofRight = 1, Sonar = 2 };

    explicit SensorLog(const LogParams& p) : p_(p) {}
    ~SensorLog() { close(); }

    // Creates the run folder, the three CSVs (with header), the 'current' link,
    // and deletes old runs. Returns false (and logging stays off) on any error.
    // run_name: folder name; empty = local time now (YYYY-MM-DD_HH-MM-SS).
    bool open(std::string* error, const std::string& run_name = "");
    void close();

    // raw_mm / median_mm < 0 = empty cell. now_mono_ms drives the 1 s flush.
    void write(Sensor s, double t_wall, int raw_mm, int median_mm, bool is_close, bool beep, int64_t now_mono_ms);
    void flush();

    bool active() const { return active_; }
    const std::string& run_dir() const { return run_dir_; }
    long rows() const { return rows_; }

private:
    bool enough_space() const;
    void prune_old_runs() const;

    LogParams p_;
    std::FILE* f_[3] = {nullptr, nullptr, nullptr};
    std::string run_dir_;
    bool active_ = false;
    long rows_ = 0;
    int64_t last_flush_ms_ = 0;
    int64_t last_space_check_ms_ = 0;
};

// True for folder names this logger creates ("2026-12-09_17-30-05"); pruning
// never touches anything else in the log directory.
bool is_run_dir_name(const std::string& name);

}  // namespace sw
