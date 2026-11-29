# Toolchain file for the Arm GNU Toolchain (arm-none-eabi).
# Finds the compiler on PATH, in ARM_TOOLCHAIN_DIR, or in the default winget install folder.

set(CMAKE_SYSTEM_NAME Generic)
set(CMAKE_SYSTEM_PROCESSOR arm)
set(CMAKE_TRY_COMPILE_TARGET_TYPE STATIC_LIBRARY)

file(GLOB _ARM_DEFAULT_DIRS
    "C:/Program Files (x86)/Arm GNU Toolchain arm-none-eabi/*/bin"
    "C:/Program Files/Arm GNU Toolchain arm-none-eabi/*/bin")

find_program(ARM_GCC arm-none-eabi-gcc
    HINTS "$ENV{ARM_TOOLCHAIN_DIR}" "$ENV{ARM_TOOLCHAIN_DIR}/bin" ${_ARM_DEFAULT_DIRS}
    REQUIRED)
get_filename_component(_ARM_BIN "${ARM_GCC}" DIRECTORY)

set(CMAKE_C_COMPILER   "${_ARM_BIN}/arm-none-eabi-gcc.exe")
set(CMAKE_ASM_COMPILER "${_ARM_BIN}/arm-none-eabi-gcc.exe")
if(NOT EXISTS "${CMAKE_C_COMPILER}")            # non-Windows host
    set(CMAKE_C_COMPILER   "${_ARM_BIN}/arm-none-eabi-gcc")
    set(CMAKE_ASM_COMPILER "${_ARM_BIN}/arm-none-eabi-gcc")
endif()
find_program(CMAKE_OBJCOPY arm-none-eabi-objcopy HINTS "${_ARM_BIN}" REQUIRED)
find_program(CMAKE_SIZE    arm-none-eabi-size    HINTS "${_ARM_BIN}" REQUIRED)

set(CMAKE_FIND_ROOT_PATH_MODE_PROGRAM NEVER)
set(CMAKE_FIND_ROOT_PATH_MODE_LIBRARY ONLY)
set(CMAKE_FIND_ROOT_PATH_MODE_INCLUDE ONLY)
