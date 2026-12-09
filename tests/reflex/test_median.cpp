// =============================================================================
// test_median.cpp - unit tests for the sliding median filter (core/median.h)
// =============================================================================
#include "check.h"
#include "median.h"

using sw::MedianFilter;

TEST(median_of_odd_window) {
    MedianFilter<int> m(3);
    m.push(10);
    CHECK_EQ(m.median(), 10);
    m.push(30);
    CHECK_EQ(m.median(), 20);  // even count: mean of the two middle values
    m.push(20);
    CHECK_EQ(m.median(), 20);
}

TEST(window_slides_and_forgets_old_values) {
    MedianFilter<int> m(3);
    for (int v : {100, 100, 100}) m.push(v);
    for (int v : {5, 5}) m.push(v);  // 100, 5, 5 -> median 5
    CHECK_EQ(m.median(), 5);
    CHECK_EQ(static_cast<int>(m.size()), 3);
}

TEST(single_outlier_ignored_by_3) {
    MedianFilter<int> m(3);
    for (int v : {400, 8190, 410}) m.push(v);
    CHECK_EQ(m.median(), 410);
}

TEST(two_outliers_ignored_by_5) {
    MedianFilter<int> m(5);
    for (int v : {2400, 2405, 2800, 2790, 2398}) m.push(v);
    CHECK_EQ(m.median(), 2405);
}

TEST(clear_empties) {
    MedianFilter<int> m(5);
    m.push(1);
    m.clear();
    CHECK(m.empty());
}

TEST_MAIN()
