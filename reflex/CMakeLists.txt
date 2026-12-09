# =============================================================================
# CMakeLists.txt - build for sw-reflex (the SightWise C++ reflex layer)
#
# Three libraries, so the logic can be tested on any machine:
#   reflex_core  pure C++17: JSON, protocol, config, filters, ToF policy, floor
#                detector, arbiter, PCM/WAV, scenario. No hardware dependencies.
#   reflex_hw    drivers: I2C/VL53L0X, GPIO (libgpiod v2), ALSA, ZeroMQ, fakes.
#                Each optional library is detected with pkg-config; if it is
#                missing the matching HAVE_* macro is not defined and a fallback
#                is compiled instead (fake sensors / null audio / no IPC).
#   sw-reflex    the program (app/).
#
# Laptop:  cmake -S reflex -B reflex/build && cmake --build reflex/build -j
#          ctest --test-dir reflex/build --output-on-failure
# Pi:      sudo apt install cmake g++ libgpiod-dev libasound2-dev libzmq3-dev
#          (then the same commands)
# Force a backend off: -DREFLEX_WITH_ALSA=OFF (also _GPIOD, _ZMQ).
# =============================================================================
cmake_minimum_required(VERSION 3.16)
project(sw_reflex VERSION 1.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
if(NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE RelWithDebInfo)
endif()
add_compile_options(-Wall -Wextra)

option(REFLEX_WITH_GPIOD "Use libgpiod v2 for GPIO (real sensors)" ON)
option(REFLEX_WITH_ALSA "Use ALSA for audio output" ON)
option(REFLEX_WITH_ZMQ "Use ZeroMQ for IPC with Python" ON)

find_package(Threads REQUIRED)
find_package(PkgConfig)

set(HAVE_GPIOD OFF)
set(HAVE_ALSA OFF)
set(HAVE_ZMQ OFF)
if(PKG_CONFIG_FOUND)
  if(REFLEX_WITH_GPIOD)
    # The v2 API (gpiod_line_request, edge event buffers) starts at libgpiod 2.0.
    pkg_check_modules(GPIOD IMPORTED_TARGET libgpiod>=2.0)
    if(GPIOD_FOUND)
      set(HAVE_GPIOD ON)
    endif()
  endif()
  if(REFLEX_WITH_ALSA)
    pkg_check_modules(ALSA IMPORTED_TARGET alsa)
    if(ALSA_FOUND)
      set(HAVE_ALSA ON)
    endif()
  endif()
  if(REFLEX_WITH_ZMQ)
    pkg_check_modules(ZMQ IMPORTED_TARGET libzmq)
    if(ZMQ_FOUND)
      set(HAVE_ZMQ ON)
    endif()
  endif()
endif()
message(STATUS "sw-reflex backends: gpiod=${HAVE_GPIOD} alsa=${HAVE_ALSA} zmq=${HAVE_ZMQ}")

# ---------------------------------------------------------------- core (pure)
add_library(reflex_core STATIC
  src/core/arbiter.cpp
  src/core/config.cpp
  src/core/floor_detector.cpp
  src/core/json.cpp
  src/core/pcm.cpp
  src/core/protocol.cpp
  src/core/scenario.cpp
  src/core/sensor_log.cpp
  src/core/tof_policy.cpp
)
target_include_directories(reflex_core PUBLIC src/core)
target_link_libraries(reflex_core PUBLIC Threads::Threads)

# ---------------------------------------------------------------- hardware
add_library(reflex_hw STATIC
  src/hw/audio_alsa.cpp
  src/hw/audio_null.cpp
  src/hw/gpio.cpp
  src/hw/i2c_dev.cpp
  src/hw/ipc_zmq.cpp
  src/hw/sensors_fake.cpp
  src/hw/sensors_real.cpp
  src/hw/vl53l0x.cpp
)
target_link_libraries(reflex_hw PUBLIC reflex_core)
if(HAVE_GPIOD)
  target_compile_definitions(reflex_hw PRIVATE HAVE_GPIOD)
  target_link_libraries(reflex_hw PUBLIC PkgConfig::GPIOD)
endif()
if(HAVE_ALSA)
  target_compile_definitions(reflex_hw PRIVATE HAVE_ALSA)
  target_link_libraries(reflex_hw PUBLIC PkgConfig::ALSA)
endif()
if(HAVE_ZMQ)
  target_compile_definitions(reflex_hw PRIVATE HAVE_ZMQ)
  target_link_libraries(reflex_hw PUBLIC PkgConfig::ZMQ)
endif()

# ---------------------------------------------------------------- program
add_executable(sw-reflex
  src/app/audio_player.cpp
  src/app/main.cpp
  src/app/reflex_app.cpp
)
target_link_libraries(sw-reflex PRIVATE reflex_hw)

# ---------------------------------------------------------------- tests
enable_testing()
# The tests live with the rest of the project's tests, in <repo>/tests/reflex.
set(REFLEX_TEST_DIR ${CMAKE_CURRENT_SOURCE_DIR}/../tests/reflex)
foreach(t median floor tof_policy arbiter protocol misc sensor_log)
  add_executable(test_${t} ${REFLEX_TEST_DIR}/test_${t}.cpp)
  target_include_directories(test_${t} PRIVATE ${REFLEX_TEST_DIR})
  target_link_libraries(test_${t} PRIVATE reflex_core)
  target_compile_definitions(test_${t} PRIVATE REFLEX_SOURCE_DIR="${CMAKE_CURRENT_SOURCE_DIR}")
  add_test(NAME ${t} COMMAND test_${t})
endforeach()
# The audio player test needs the null sink from reflex_hw (no hardware used).
add_executable(test_audio_player ${REFLEX_TEST_DIR}/test_audio_player.cpp src/app/audio_player.cpp)
target_include_directories(test_audio_player PRIVATE ${REFLEX_TEST_DIR})
target_link_libraries(test_audio_player PRIVATE reflex_hw)
add_test(NAME audio_player COMMAND test_audio_player)
