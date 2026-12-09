// =============================================================================
// sensor_log.cpp - per-sensor CSV logs (see sensor_log.h)
// =============================================================================
#include "sensor_log.h"

#include <dirent.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <unistd.h>

#include <algorithm>
#include <cctype>
#include <cerrno>
#include <cstring>
#include <ctime>
#include <vector>

#include "log.h"

namespace sw {

namespace {

const char* kFileNames[3] = {"tof_left.csv", "tof_right.csv", "sonar.csv"};

bool make_dir(const std::string& path) { return ::mkdir(path.c_str(), 0755) == 0 || errno == EEXIST; }

// Deletes a run folder: it only ever holds plain files plus frames/ with plain files.
void remove_run(const std::string& path) {
    for (const std::string& d : {path + "/frames", path}) {
        if (DIR* dir = ::opendir(d.c_str())) {
            while (dirent* e = ::readdir(dir)) {
                std::string n = e->d_name;
                if (n == "." || n == ".." || n == "frames") continue;
                ::unlink((d + "/" + n).c_str());
            }
            ::closedir(dir);
        }
        ::rmdir(d.c_str());
    }
}

}  // namespace

bool is_run_dir_name(const std::string& n) {
    // YYYY-MM-DD_HH-MM-SS : 19 chars, digits except '-' at 4,7,13,16 and '_' at 10
    if (n.size() != 19) return false;
    for (std::size_t i = 0; i < n.size(); ++i) {
        char want = (i == 4 || i == 7 || i == 13 || i == 16) ? '-' : (i == 10 ? '_' : '0');
        if (want == '0' ? !std::isdigit(static_cast<unsigned char>(n[i])) : n[i] != want) return false;
    }
    return true;
}

bool SensorLog::open(std::string* error, const std::string& run_name) {
    if (!p_.enabled) return false;
    std::string name = run_name;
    if (name.empty()) {
        char buf[32];
        std::time_t now = std::time(nullptr);
        std::tm tm{};
        localtime_r(&now, &tm);
        std::strftime(buf, sizeof buf, "%Y-%m-%d_%H-%M-%S", &tm);
        name = buf;
    }
    if (!make_dir(p_.dir)) {
        if (error) *error = "cannot create " + p_.dir + ": " + std::strerror(errno);
        return false;
    }
    if (!enough_space()) {
        if (error) *error = "less than " + std::to_string(p_.min_free_mb) + " MB free on the card";
        return false;
    }
    run_dir_ = p_.dir + "/" + name;
    if (!make_dir(run_dir_)) {
        if (error) *error = "cannot create " + run_dir_ + ": " + std::strerror(errno);
        return false;
    }
    for (int i = 0; i < 3; ++i) {
        std::string path = run_dir_ + "/" + kFileNames[i];
        f_[i] = std::fopen(path.c_str(), "w");
        if (!f_[i]) {
            if (error) *error = "cannot open " + path + ": " + std::strerror(errno);
            close();
            return false;
        }
        std::fputs("t_wall,raw_mm,median_mm,close,beep\n", f_[i]);
    }
    // 'current' -> newest run (relative target, so the folder can be copied anywhere).
    std::string link = p_.dir + "/current", tmp = link + ".tmp";
    ::unlink(tmp.c_str());
    if (::symlink(name.c_str(), tmp.c_str()) == 0) ::rename(tmp.c_str(), link.c_str());  // atomic replace
    prune_old_runs();
    active_ = true;
    return true;
}

void SensorLog::close() {
    for (auto& f : f_)
        if (f) {
            std::fclose(f);
            f = nullptr;
        }
    active_ = false;
}

void SensorLog::write(Sensor s, double t_wall, int raw_mm, int median_mm, bool is_close, bool beep, int64_t now_ms) {
    if (!active_) return;
    std::FILE* f = f_[s];
    std::fprintf(f, "%.3f,", t_wall);
    if (raw_mm >= 0) std::fprintf(f, "%d", raw_mm);
    std::fputc(',', f);
    if (median_mm >= 0) std::fprintf(f, "%d", median_mm);
    std::fprintf(f, ",%d,%d\n", is_close ? 1 : 0, beep ? 1 : 0);
    ++rows_;

    if (now_ms - last_flush_ms_ >= 1000) {  // write the buffered rows to the card once per second
        last_flush_ms_ = now_ms;
        flush();
    }
    if (now_ms - last_space_check_ms_ >= 60000) {  // once a minute: is the card filling up?
        last_space_check_ms_ = now_ms;
        if (!enough_space()) {
            logf("log", "less than %d MB free: sensor logging stopped", p_.min_free_mb);
            close();
        }
    }
}

void SensorLog::flush() {
    for (auto* f : f_)
        if (f) std::fflush(f);
}

bool SensorLog::enough_space() const {
    struct statvfs st{};
    if (::statvfs(p_.dir.c_str(), &st) != 0) return true;  // can't tell: don't block logging
    double free_mb = static_cast<double>(st.f_bavail) * st.f_frsize / (1024.0 * 1024.0);
    return free_mb >= p_.min_free_mb;
}

void SensorLog::prune_old_runs() const {
    std::vector<std::string> runs;
    if (DIR* dir = ::opendir(p_.dir.c_str())) {
        while (dirent* e = ::readdir(dir))
            if (is_run_dir_name(e->d_name)) runs.push_back(e->d_name);
        ::closedir(dir);
    }
    std::sort(runs.begin(), runs.end());  // the name is the date, so sorted = oldest first
    int extra = static_cast<int>(runs.size()) - std::max(1, p_.keep_runs);
    for (int i = 0; i < extra; ++i) remove_run(p_.dir + "/" + runs[i]);
}

}  // namespace sw
