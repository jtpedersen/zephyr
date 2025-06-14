# SPDX-License-Identifier: Apache-2.0

cmake_minimum_required(VERSION 3.20.0)
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(blinky_zpp)

target_sources(app PRIVATE src/main.cpp)

  # to handle the missing static initializer guards :fingerscrossed: this is only used from a single thread during start up
target_compile_options(app PRIVATE -fno-threadsafe-statics)

