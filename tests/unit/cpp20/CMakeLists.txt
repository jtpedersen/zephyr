cmake_minimum_required(VERSION 3.20.0)

project(CPP2X)
find_package(Zephyr COMPONENTS unittest REQUIRED HINTS $ENV{ZEPHYR_BASE})



# set(CMAKE_CXX_STANDARD 20)
# set(CMAKE_CXX_FLAGS "${CMAKE_CXX_FLAGS} -std=gnu++20")
# set(CMAKE_BUILD_TYPE Debug)

target_sources(testbinary PRIVATE main.cpp)
