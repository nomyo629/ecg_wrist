cmake_minimum_required(VERSION 3.20)

set(CMAKE_TOOLCHAIN_FILE ${CMAKE_CURRENT_SOURCE_DIR}/cmake/arm-none-eabi.cmake)
if(NOT CMAKE_BUILD_TYPE)
    set(CMAKE_BUILD_TYPE MinSizeRel)
endif()

project(ecg_wrist C ASM)

set(MCU_FLAGS -mcpu=cortex-m4 -mthumb -mfpu=fpv4-sp-d16 -mfloat-abi=hard)

set(VENDOR ${CMAKE_CURRENT_SOURCE_DIR}/vendor)

add_executable(ecg_wrist.elf
    src/main.c
    src/clock.c
    src/dfu_entry.c
    src/spi.c
    src/ads1220.c
    src/ad8232.c
    src/acq.c
    src/sdcard.c
    src/diskio.c
    src/ecglog.c
    src/syscalls.c
    ${VENDOR}/fatfs/ff.c
    ${VENDOR}/cmsis/device/system_stm32f4xx.c
    ${VENDOR}/cmsis/device/startup_stm32f411xe.s
)

target_compile_definitions(ecg_wrist.elf PRIVATE STM32F411xE HSE_VALUE=25000000)

target_include_directories(ecg_wrist.elf PRIVATE
    src
    ${VENDOR}/cmsis/core
    ${VENDOR}/cmsis/device
    ${VENDOR}/fatfs
)

target_compile_options(ecg_wrist.elf PRIVATE
    ${MCU_FLAGS}
    $<$<COMPILE_LANGUAGE:C>:-std=c11 -Wall -Wextra -ffunction-sections -fdata-sections -g3>
    $<$<COMPILE_LANGUAGE:ASM>:-x assembler-with-cpp>
)
# Vendor code: keep its warnings out of our build output.
set_source_files_properties(${VENDOR}/fatfs/ff.c ${VENDOR}/cmsis/device/system_stm32f4xx.c
    PROPERTIES COMPILE_OPTIONS "-w")

target_link_options(ecg_wrist.elf PRIVATE
    ${MCU_FLAGS}
    -T${CMAKE_CURRENT_SOURCE_DIR}/STM32F411CEUx_FLASH.ld
    --specs=nano.specs --specs=nosys.specs
    -Wl,--gc-sections
    -Wl,-Map=${CMAKE_CURRENT_BINARY_DIR}/ecg_wrist.map
    -Wl,--print-memory-usage
    -Wl,--no-warn-rwx-segments
)

add_custom_command(TARGET ecg_wrist.elf POST_BUILD
    COMMAND ${CMAKE_OBJCOPY} -O binary ecg_wrist.elf ecg_wrist.bin
    COMMAND ${CMAKE_OBJCOPY} -O ihex   ecg_wrist.elf ecg_wrist.hex
    COMMAND ${CMAKE_SIZE} ecg_wrist.elf
    WORKING_DIRECTORY ${CMAKE_CURRENT_BINARY_DIR}
    COMMENT "Creating ecg_wrist.bin / ecg_wrist.hex")
