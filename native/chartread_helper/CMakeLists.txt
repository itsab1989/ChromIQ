# Derived from ArgyllCMS, Copyright Graeme W. Gill, AGPLv3; see NOTICE.
# chromiq-chartread — ChromIQ's chart-reading engine (issue #126).
#
# A fork of ArgyllCMS chartread.c (AGPL-3.0, Graeme W. Gill) linked against
# the vendored standalone instrument library under ../instlib (GPLv2+, the
# file set of Graeme's own instlib.ksh packaging). Library sources are
# compiled byte-identical to upstream except recorded patches: rspl1.c's
# set_rspl grid index (iv[-0-1], not upstream's iv[-1-1]; without it every
# -K/-I chart's .ti3 got an all-nan CAL table), conv.c's #148 beep, and the
# i1Pro 2 indicator lights (i1pro_imp.c/.h, i1pro.c; Preferences > Beta,
# inert unless the helper is started with --i1pro2-lights). All are listed
# in ../instlib/PROVENANCE.md and re-applied by scripts/vendor_instlib.py. Every other ChromIQ change lives in
# chromiq_chartread.c / chromiq_json.c behind CHROMIQ_EXT, so a new Argyll
# release rebases by re-vendoring + re-applying a small diff.
cmake_minimum_required(VERSION 3.15)
project(chromiq_chartread C)

set(CMAKE_C_STANDARD 99)
if(NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE Release)
endif()

set(INSTLIB "${CMAKE_CURRENT_SOURCE_DIR}/../instlib")

# No build machine's folder names in the binary (4.3.59 review): i1pro3_imp.c's
# asserts print __FILE__, which is the absolute source path, so the committed
# helper carried the builder's home folder. The source root (the folder that
# holds native/) becomes "." in __FILE__ and in any debug info, so the binary is
# also the same whatever folder it is built from. gcc 8+ and clang 10+ (every
# CI toolchain: AppleClang, Linux gcc, mingw-w64 gcc, llvm-mingw clang) take
# -ffile-prefix-map; each flag is checked first, so an older compiler builds as
# before. MSVC is not used by any build here, and its equivalent (/d1trimfile)
# is undocumented, so it is left alone.
get_filename_component(_cq_source_root "${CMAKE_CURRENT_SOURCE_DIR}/../.." ABSOLUTE)
include(CheckCCompilerFlag)
if(NOT MSVC)
  check_c_compiler_flag("-ffile-prefix-map=${_cq_source_root}=." CQ_HAS_FILE_PREFIX_MAP)
  if(CQ_HAS_FILE_PREFIX_MAP)
    add_compile_options("-ffile-prefix-map=${_cq_source_root}=.")
  else()
    check_c_compiler_flag("-fmacro-prefix-map=${_cq_source_root}=." CQ_HAS_MACRO_PREFIX_MAP)
    if(CQ_HAS_MACRO_PREFIX_MAP)
      add_compile_options("-fmacro-prefix-map=${_cq_source_root}=.")
    endif()
  endif()
endif()

# Mirror of spectro/Makefile.SA: OBJS + INSOBJS + SUPOBJS.
set(INSTLIB_UNITS
  conv sa_conv aglob inst numsup rspl1 icoms usbio hidio insttypes
  disptechs rspec xrga pollem xspect xdg_bds ccss ccmx pars cgats
  xcolorants xcal
  dtp20 dtp22 dtp41 dtp51 dtp92 ss ss_imp i1disp i1d3 i1pro i1pro_imp
  i1pro3 i1pro3_imp munki munki_imp hcfr huey colorhug spyd2 spydX
  specbos kleink10 smcube spydX2
  instappsup
)
set(INSTLIB_SOURCES "")
foreach(u ${INSTLIB_UNITS})
  list(APPEND INSTLIB_SOURCES "${INSTLIB}/${u}.c")
endforeach()
# ChromIQ's own (4.3.148): the drivers hand it copies of a strip's light.
list(APPEND INSTLIB_SOURCES "${CMAKE_CURRENT_SOURCE_DIR}/chromiq_striplight.c")

# The non-macOS USB/HID backends need icmUTF16 / icmUTF16toUTF8 from Argyll's
# icc library (macOS's IOKit backend doesn't). We supply them ourselves rather
# than vendor 4600 lines of icc_util.c — see chromiq_utf_compat.[ch].
add_library(instlib STATIC ${INSTLIB_SOURCES}
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_utf_compat.c)
target_include_directories(instlib PUBLIC ${INSTLIB} ${CMAKE_CURRENT_SOURCE_DIR})
# Makefile.SA CCDEFINES, verbatim.
target_compile_definitions(instlib PUBLIC
  SALONEINSTLIB ALLINSTS ENABLE_SERIAL ENABLE_FAST_SERIAL ENABLE_USB)
if(WIN32)
  # EN_LIBUSB0: select Argyll's libusb0 USB backend (usbio_w0.c) — the driver
  # ChromIQ already installs via core/usb_driver_installer.py, and Argyll's own
  # default (Jamtop USE_LIBUSB0 = true). Without it usbio.c #errors out.
  target_compile_definitions(instlib PUBLIC NT EN_LIBUSB0)
  # Force-include the UTF compat shim so usbio_w0/hidio see icmUTF16.
  # -Wno-implicit-function-declaration: same as the mac/Linux branches —
  # Argyll 3.5.0 SALONEINSTLIB misses a few prototypes (sa_Clamp3); upstream
  # warns, modern clang errors. No source patch for it.
  target_compile_options(instlib PRIVATE
    -Wno-implicit-function-declaration
    -include "${CMAKE_CURRENT_SOURCE_DIR}/chromiq_utf_compat.h")
elseif(APPLE)
  # NOT UNIX_APPLE. That symbol also selects Argyll's macOS HID/USB code paths
  # (hidio.c, icoms_ux.c, usbio.c — 81 uses across 20 files), and this engine
  # talks to instruments perfectly well through the generic UNIX ones. Swapping
  # the whole communication layer to fix a beep would be a very poor trade.
  #
  # CHROMIQ_APPLE_BEEP is scoped to exactly one thing: conv.c's msec_beep. Under
  # plain UNIX that writes a BEL character to stdout — and ChromIQ reads the
  # engine's stdout as its JSON channel, so the "ready to scan" cue after you
  # press the instrument's button went into the pipe and was never heard
  # (#148, Knut: "The sound of the instrument button click … does not play when
  # clicking button during measurement. This worked before through 200 beta
  # releases"). Stock ArgyllCMS is built with UNIX_APPLE and so beeped; this
  # engine never was. AudioToolbox is already linked below.
  target_compile_definitions(instlib PUBLIC UNIX CHROMIQ_APPLE_BEEP)
  # -Wno-implicit-function-declaration: Argyll 3.5.0's SALONEINSTLIB mode
  # misses a few prototypes (e.g. sa_Clamp3); upstream builds treat that as
  # a warning, modern clang as an error. No source patch for it.
  target_compile_options(instlib PRIVATE -fpascal-strings -Wno-sign-compare
    -Wno-implicit-function-declaration)
else()
  target_compile_definitions(instlib PUBLIC UNIX)
  # Linux uses usbio_lx.c — same icmUTF16 need as Windows.
  target_compile_options(instlib PRIVATE -Wno-sign-compare
    -Wno-implicit-function-declaration
    -include "${CMAKE_CURRENT_SOURCE_DIR}/chromiq_utf_compat.h")
endif()

add_executable(chromiq-chartread
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_chartread.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_json.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_margin.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_replay.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_dualscan.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_cal.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_stubs.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_usbwatch.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_tablescan.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_presswait.c
  ${INSTLIB}/alphix.c
)
target_include_directories(chromiq-chartread PRIVATE
  ${INSTLIB} ${CMAKE_CURRENT_SOURCE_DIR})
target_link_libraries(chromiq-chartread PRIVATE instlib)

# The i1Pro 2 lights test (Preferences > Beta, 2026-11-13): the real vendored
# driver on a fake USB layer. Not part of a normal build (EXCLUDE_FROM_ALL);
# tests/test_i1pro2_lights_driver.py builds it with
#   cmake --build <build> --target i1pro2_lights_test
add_executable(i1pro2_lights_test EXCLUDE_FROM_ALL
  ${CMAKE_CURRENT_SOURCE_DIR}/tests/i1pro2_lights_test.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_stubs.c
  ${INSTLIB}/alphix.c
)
target_include_directories(i1pro2_lights_test PRIVATE
  ${INSTLIB} ${CMAKE_CURRENT_SOURCE_DIR})
target_link_libraries(i1pro2_lights_test PRIVATE instlib)
add_executable(i1pro3_lights_test EXCLUDE_FROM_ALL
  ${CMAKE_CURRENT_SOURCE_DIR}/tests/i1pro3_lights_test.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_stubs.c
  ${INSTLIB}/alphix.c
)
target_include_directories(i1pro3_lights_test PRIVATE
  ${INSTLIB} ${CMAKE_CURRENT_SOURCE_DIR})
target_link_libraries(i1pro3_lights_test PRIVATE instlib)
# The lights Beta's two choices (2026-11-13): one whole instrument life per
# combination; tests/test_i1pro2_lights_modes.py builds and reads it.
add_executable(i1pro2_lights_modes_test EXCLUDE_FROM_ALL
  ${CMAKE_CURRENT_SOURCE_DIR}/tests/i1pro2_lights_modes_test.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_stubs.c
  ${INSTLIB}/alphix.c
)
target_include_directories(i1pro2_lights_modes_test PRIVATE
  ${INSTLIB} ${CMAKE_CURRENT_SOURCE_DIR})
target_link_libraries(i1pro2_lights_modes_test PRIVATE instlib)
# The ruler check Beta (2026-11-14): a strip scan through the real driver on
# the fake USB layer (tests/test_ruler_scan_trace.py).
add_executable(i1pro_ruler_scan_test EXCLUDE_FROM_ALL
  ${CMAKE_CURRENT_SOURCE_DIR}/tests/i1pro_ruler_scan_test.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_stubs.c
  ${INSTLIB}/alphix.c
)
target_include_directories(i1pro_ruler_scan_test PRIVATE
  ${INSTLIB} ${CMAKE_CURRENT_SOURCE_DIR})
target_link_libraries(i1pro_ruler_scan_test PRIVATE instlib)
add_executable(i1pro3_ruler_test EXCLUDE_FROM_ALL
  ${CMAKE_CURRENT_SOURCE_DIR}/tests/i1pro3_ruler_test.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_stubs.c
  ${INSTLIB}/alphix.c
)
target_include_directories(i1pro3_ruler_test PRIVATE
  ${INSTLIB} ${CMAKE_CURRENT_SOURCE_DIR})
target_link_libraries(i1pro3_ruler_test PRIVATE instlib)
# 4.3.148: the four recognisers with ChromIQ's copy of a strip's light off and
# armed (tests/test_4448_every_refused_strip_leaves_its_light.py).
add_executable(strip_light_test EXCLUDE_FROM_ALL
  ${CMAKE_CURRENT_SOURCE_DIR}/tests/strip_light_test.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_stubs.c
  ${INSTLIB}/alphix.c
)
target_include_directories(strip_light_test PRIVATE
  ${INSTLIB} ${CMAKE_CURRENT_SOURCE_DIR})
target_link_libraries(strip_light_test PRIVATE instlib)
# ...and against the base branch's i1pro.c / i1pro_imp.c / i1pro_imp.h
# (feat/lights-i1pro3-signals 6de402163) for tests/data/i1pro_ruler_base_trace.txt
# (scripts/make_ruler_base_fixtures.py, -DCQ_BASE_I1PRO_DIR=<folder>).
if(CQ_BASE_I1PRO_DIR)
  set(_cq_base_sources ${INSTLIB_SOURCES})
  list(REMOVE_ITEM _cq_base_sources "${INSTLIB}/i1pro.c" "${INSTLIB}/i1pro_imp.c")
  add_library(instlib_base_i1pro STATIC EXCLUDE_FROM_ALL ${_cq_base_sources}
    "${CQ_BASE_I1PRO_DIR}/i1pro.c" "${CQ_BASE_I1PRO_DIR}/i1pro_imp.c"
    ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_utf_compat.c)
  get_target_property(_cq_defsb instlib COMPILE_DEFINITIONS)
  get_target_property(_cq_idefsb instlib INTERFACE_COMPILE_DEFINITIONS)
  get_target_property(_cq_optsb instlib COMPILE_OPTIONS)
  target_compile_definitions(instlib_base_i1pro PUBLIC ${_cq_defsb} ${_cq_idefsb})
  if(_cq_optsb)
    target_compile_options(instlib_base_i1pro PRIVATE ${_cq_optsb})
  endif()
  target_include_directories(instlib_base_i1pro BEFORE PUBLIC "${CQ_BASE_I1PRO_DIR}")
  target_include_directories(instlib_base_i1pro PUBLIC ${INSTLIB} ${CMAKE_CURRENT_SOURCE_DIR})
  add_executable(i1pro_ruler_scan_test_base EXCLUDE_FROM_ALL
    ${CMAKE_CURRENT_SOURCE_DIR}/tests/i1pro_ruler_scan_test.c
    ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_stubs.c
    ${INSTLIB}/alphix.c
  )
  target_compile_definitions(i1pro_ruler_scan_test_base PRIVATE CQ_BASE)
  target_link_libraries(i1pro_ruler_scan_test_base PRIVATE instlib_base_i1pro)
endif()
# ...and for the i1Pro 3 (2026-11-14): tests/test_i1pro3_lights_modes.py.
add_executable(i1pro3_lights_modes_test EXCLUDE_FROM_ALL
  ${CMAKE_CURRENT_SOURCE_DIR}/tests/i1pro3_lights_modes_test.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_stubs.c
  ${INSTLIB}/alphix.c
)
target_include_directories(i1pro3_lights_modes_test PRIVATE
  ${INSTLIB} ${CMAKE_CURRENT_SOURCE_DIR})
target_link_libraries(i1pro3_lights_modes_test PRIVATE instlib)

# ...and the same tests against Argyll's own, UNPATCHED i1pro_imp.c, i1pro.c,
# i1pro_imp.h and the i1pro3 counterparts, for the option-off wire trace to be compared byte for byte. The
# test writes those three files (the vendored ones with the recorded patches
# undone, checked against PROVENANCE.md's upstream sha256) into a folder of
# its own and configures with -DCQ_UPSTREAM_I1PRO_DIR=<that folder>.
if(CQ_UPSTREAM_I1PRO_DIR)
  set(_cq_up_sources ${INSTLIB_SOURCES})
  list(REMOVE_ITEM _cq_up_sources "${INSTLIB}/i1pro.c" "${INSTLIB}/i1pro_imp.c"
    "${INSTLIB}/i1pro3.c" "${INSTLIB}/i1pro3_imp.c")
  add_library(instlib_upstream_i1pro STATIC EXCLUDE_FROM_ALL ${_cq_up_sources}
    "${CQ_UPSTREAM_I1PRO_DIR}/i1pro.c" "${CQ_UPSTREAM_I1PRO_DIR}/i1pro_imp.c"
    "${CQ_UPSTREAM_I1PRO_DIR}/i1pro3.c" "${CQ_UPSTREAM_I1PRO_DIR}/i1pro3_imp.c"
    ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_utf_compat.c)
  get_target_property(_cq_defs instlib COMPILE_DEFINITIONS)
  get_target_property(_cq_idefs instlib INTERFACE_COMPILE_DEFINITIONS)
  get_target_property(_cq_opts instlib COMPILE_OPTIONS)
  target_compile_definitions(instlib_upstream_i1pro PUBLIC ${_cq_defs} ${_cq_idefs})
  if(_cq_opts)
    target_compile_options(instlib_upstream_i1pro PRIVATE ${_cq_opts})
  endif()
  target_include_directories(instlib_upstream_i1pro BEFORE PUBLIC
    "${CQ_UPSTREAM_I1PRO_DIR}")
  target_include_directories(instlib_upstream_i1pro PUBLIC
    ${INSTLIB} ${CMAKE_CURRENT_SOURCE_DIR})
  add_executable(i1pro2_lights_test_upstream EXCLUDE_FROM_ALL
    ${CMAKE_CURRENT_SOURCE_DIR}/tests/i1pro2_lights_test.c
    ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_stubs.c
    ${INSTLIB}/alphix.c
  )
  target_compile_definitions(i1pro2_lights_test_upstream PRIVATE CQ_UPSTREAM)
  target_link_libraries(i1pro2_lights_test_upstream PRIVATE instlib_upstream_i1pro)
  add_executable(i1pro3_lights_test_upstream EXCLUDE_FROM_ALL
    ${CMAKE_CURRENT_SOURCE_DIR}/tests/i1pro3_lights_test.c
    ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_stubs.c
    ${INSTLIB}/alphix.c
  )
  target_compile_definitions(i1pro3_lights_test_upstream PRIVATE CQ_UPSTREAM)
  target_link_libraries(i1pro3_lights_test_upstream PRIVATE instlib_upstream_i1pro)
endif()

# ...and the same life against ChromIQ 4.3.33's own i1pro.c / i1pro_imp.c /
# i1pro_imp.h (ee661dc65), for the regression fixture
# tests/data/i1pro2_lights_v4333_trace.txt. scripts/make_lights_v4333_fixture.py
# writes those files into a folder and configures with
# -DCQ_V4333_I1PRO_DIR=<that folder>.
if(CQ_V4333_I1PRO_DIR)
  set(_cq_v4_sources ${INSTLIB_SOURCES})
  list(REMOVE_ITEM _cq_v4_sources "${INSTLIB}/i1pro.c" "${INSTLIB}/i1pro_imp.c")
  add_library(instlib_v4333_i1pro STATIC EXCLUDE_FROM_ALL ${_cq_v4_sources}
    "${CQ_V4333_I1PRO_DIR}/i1pro.c" "${CQ_V4333_I1PRO_DIR}/i1pro_imp.c"
    ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_utf_compat.c)
  get_target_property(_cq_defs4 instlib COMPILE_DEFINITIONS)
  get_target_property(_cq_idefs4 instlib INTERFACE_COMPILE_DEFINITIONS)
  get_target_property(_cq_opts4 instlib COMPILE_OPTIONS)
  target_compile_definitions(instlib_v4333_i1pro PUBLIC ${_cq_defs4} ${_cq_idefs4})
  if(_cq_opts4)
    target_compile_options(instlib_v4333_i1pro PRIVATE ${_cq_opts4})
  endif()
  target_include_directories(instlib_v4333_i1pro BEFORE PUBLIC
    "${CQ_V4333_I1PRO_DIR}")
  target_include_directories(instlib_v4333_i1pro PUBLIC
    ${INSTLIB} ${CMAKE_CURRENT_SOURCE_DIR})
  add_executable(i1pro2_lights_modes_test_v4333 EXCLUDE_FROM_ALL
    ${CMAKE_CURRENT_SOURCE_DIR}/tests/i1pro2_lights_modes_test.c
    ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_stubs.c
    ${INSTLIB}/alphix.c
  )
  target_compile_definitions(i1pro2_lights_modes_test_v4333 PRIVATE CQ_V4333)
  target_link_libraries(i1pro2_lights_modes_test_v4333 PRIVATE instlib_v4333_i1pro)
endif()

# ...and both lives against ChromIQ 4.3.34's own i1pro*.c / i1pro*_imp.c /
# i1pro*_imp.h (the v4.3.34 tag), for the regression fixtures
# tests/data/i1pro2_lights_v4334_trace.txt and i1pro3_lights_v4334_trace.txt.
# scripts/make_lights_v4334_fixtures.py writes those six files into a folder
# and configures with -DCQ_V4334_I1PRO_DIR=<that folder>.
if(CQ_V4334_I1PRO_DIR)
  set(_cq_v34_sources ${INSTLIB_SOURCES})
  list(REMOVE_ITEM _cq_v34_sources "${INSTLIB}/i1pro.c" "${INSTLIB}/i1pro_imp.c"
       "${INSTLIB}/i1pro3.c" "${INSTLIB}/i1pro3_imp.c")
  add_library(instlib_v4334_i1pro STATIC EXCLUDE_FROM_ALL ${_cq_v34_sources}
    "${CQ_V4334_I1PRO_DIR}/i1pro.c" "${CQ_V4334_I1PRO_DIR}/i1pro_imp.c"
    "${CQ_V4334_I1PRO_DIR}/i1pro3.c" "${CQ_V4334_I1PRO_DIR}/i1pro3_imp.c"
    ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_utf_compat.c)
  get_target_property(_cq_defs34 instlib COMPILE_DEFINITIONS)
  get_target_property(_cq_idefs34 instlib INTERFACE_COMPILE_DEFINITIONS)
  get_target_property(_cq_opts34 instlib COMPILE_OPTIONS)
  target_compile_definitions(instlib_v4334_i1pro PUBLIC ${_cq_defs34} ${_cq_idefs34})
  if(_cq_opts34)
    target_compile_options(instlib_v4334_i1pro PRIVATE ${_cq_opts34})
  endif()
  target_include_directories(instlib_v4334_i1pro BEFORE PUBLIC
    "${CQ_V4334_I1PRO_DIR}")
  target_include_directories(instlib_v4334_i1pro PUBLIC
    ${INSTLIB} ${CMAKE_CURRENT_SOURCE_DIR})
  add_executable(i1pro2_lights_modes_test_v4334 EXCLUDE_FROM_ALL
    ${CMAKE_CURRENT_SOURCE_DIR}/tests/i1pro2_lights_modes_test.c
    ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_stubs.c
    ${INSTLIB}/alphix.c
  )
  target_link_libraries(i1pro2_lights_modes_test_v4334 PRIVATE instlib_v4334_i1pro)
  add_executable(i1pro3_lights_modes_test_v4334 EXCLUDE_FROM_ALL
    ${CMAKE_CURRENT_SOURCE_DIR}/tests/i1pro3_lights_modes_test.c
    ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_stubs.c
    ${INSTLIB}/alphix.c
  )
  target_compile_definitions(i1pro3_lights_modes_test_v4334 PRIVATE CQ_V4334)
  target_link_libraries(i1pro3_lights_modes_test_v4334 PRIVATE instlib_v4334_i1pro)
endif()

# 4.3.36: the same fake-USB lives with the helper's USB watch installed
# (chromiq_usbwatch.c, read-only), for tests/test_usb_failure_detail.py to
# prove the wire is byte for byte the same; and the watch's own test, with
# failures injected on the fake layer.
foreach(_cq_w i1pro2_lights_modes_test i1pro3_lights_modes_test
        i1pro_ruler_scan_test)
  add_executable(${_cq_w}_watched EXCLUDE_FROM_ALL
    ${CMAKE_CURRENT_SOURCE_DIR}/tests/${_cq_w}.c
    ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_stubs.c
    ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_usbwatch.c
    ${INSTLIB}/alphix.c
  )
  target_compile_definitions(${_cq_w}_watched PRIVATE CQ_WATCHED)
  target_include_directories(${_cq_w}_watched PRIVATE
    ${INSTLIB} ${CMAKE_CURRENT_SOURCE_DIR})
  target_link_libraries(${_cq_w}_watched PRIVATE instlib)
endforeach()
add_executable(usb_failure_detail_test EXCLUDE_FROM_ALL
  ${CMAKE_CURRENT_SOURCE_DIR}/tests/usb_failure_detail_test.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_stubs.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_usbwatch.c
  ${INSTLIB}/alphix.c
)
target_include_directories(usb_failure_detail_test PRIVATE
  ${INSTLIB} ${CMAKE_CURRENT_SOURCE_DIR})
target_link_libraries(usb_failure_detail_test PRIVATE instlib)

# 4.3.37: the same lives against ChromIQ 4.3.36's i1pro.c / i1pro_imp.c /
# i1pro_imp.h (the v4.3.36 tag; = 4.3.34 / 4.3.35 for the i1Pro 2's lights),
# built with CQ_V4336: under the slow instrument they must LOSE triggers
# (tests/test_i1pro2_lights_quiet.py writes those files and configures with
# -DCQ_V4336_I1PRO_DIR=<that folder>).
if(CQ_V4336_I1PRO_DIR)
  set(_cq_v36_sources ${INSTLIB_SOURCES})
  list(REMOVE_ITEM _cq_v36_sources "${INSTLIB}/i1pro.c" "${INSTLIB}/i1pro_imp.c")
  add_library(instlib_v4336_i1pro STATIC EXCLUDE_FROM_ALL ${_cq_v36_sources}
    "${CQ_V4336_I1PRO_DIR}/i1pro.c" "${CQ_V4336_I1PRO_DIR}/i1pro_imp.c"
    ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_utf_compat.c)
  get_target_property(_cq_defs36 instlib COMPILE_DEFINITIONS)
  get_target_property(_cq_idefs36 instlib INTERFACE_COMPILE_DEFINITIONS)
  get_target_property(_cq_opts36 instlib COMPILE_OPTIONS)
  target_compile_definitions(instlib_v4336_i1pro PUBLIC ${_cq_defs36} ${_cq_idefs36})
  if(_cq_opts36)
    target_compile_options(instlib_v4336_i1pro PRIVATE ${_cq_opts36})
  endif()
  target_include_directories(instlib_v4336_i1pro BEFORE PUBLIC
    "${CQ_V4336_I1PRO_DIR}")
  target_include_directories(instlib_v4336_i1pro PUBLIC
    ${INSTLIB} ${CMAKE_CURRENT_SOURCE_DIR})
  add_executable(i1pro2_lights_modes_test_v4336 EXCLUDE_FROM_ALL
    ${CMAKE_CURRENT_SOURCE_DIR}/tests/i1pro2_lights_modes_test.c
    ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_stubs.c
    ${INSTLIB}/alphix.c
  )
  target_compile_definitions(i1pro2_lights_modes_test_v4336 PRIVATE CQ_V4336)
  target_link_libraries(i1pro2_lights_modes_test_v4336 PRIVATE instlib_v4336_i1pro)
endif()

# Windows: a VERSIONINFO like ChromIQ.exe's (native/win_version.cmake).
include(${CMAKE_CURRENT_SOURCE_DIR}/../win_version.cmake)
chromiq_add_win_version(chromiq-chartread
  "ChromIQ chart-reading engine (ArgyllCMS chartread)"
  "Copyright (c) Graeme W. Gill (ArgyllCMS) and Sebastian Reiprich, AGPL-3.0")

# "X-Rite i1Pro 3: keep M0, M1 and M2" (Beta, 2026-11-15): the driver's
# conversion asked for one condition and for three (tests/test_i1pro3_conditions_driver.py).
add_executable(i1pro3_conditions_test EXCLUDE_FROM_ALL
  ${CMAKE_CURRENT_SOURCE_DIR}/tests/i1pro3_conditions_test.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_stubs.c
  ${INSTLIB}/alphix.c
)
target_include_directories(i1pro3_conditions_test PRIVATE
  ${INSTLIB} ${CMAKE_CURRENT_SOURCE_DIR})
target_link_libraries(i1pro3_conditions_test PRIVATE instlib)

# The i1iO 2 table scan (study, 2026-11-16): the i1Pro 2's part of a row scan
# on the fake USB layer (tests/test_i1io_table_scan.py).
add_executable(i1io_table_scan_test EXCLUDE_FROM_ALL
  ${CMAKE_CURRENT_SOURCE_DIR}/tests/i1io_table_scan_test.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_stubs.c
  ${INSTLIB}/alphix.c
)
target_include_directories(i1io_table_scan_test PRIVATE
  ${INSTLIB} ${CMAKE_CURRENT_SOURCE_DIR})
target_link_libraries(i1io_table_scan_test PRIVATE instlib)

# The i1Pro 2 dual scan (step 1, 2026-11-18): the arithmetic alone, no
# instrument (tests/test_i1pro2_dual_scan_engine.py).
add_executable(i1pro2_dual_maths_test EXCLUDE_FROM_ALL
  ${CMAKE_CURRENT_SOURCE_DIR}/tests/i1pro2_dual_maths_test.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_dualscan.c
)
target_include_directories(i1pro2_dual_maths_test PRIVATE ${CMAKE_CURRENT_SOURCE_DIR})
if(NOT WIN32)
  target_link_libraries(i1pro2_dual_maths_test PRIVATE m)
endif()

# The i1Pro 2 dual scan, step 2 (2026-11-18): its requests through the real
# driver on the fake USB layer (tests/test_i1pro2_dual_scan_device.py).
add_executable(i1pro2_dual_test EXCLUDE_FROM_ALL
  ${CMAKE_CURRENT_SOURCE_DIR}/tests/i1pro2_dual_test.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_dualscan.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_stubs.c
  ${INSTLIB}/alphix.c
)
target_include_directories(i1pro2_dual_test PRIVATE
  ${INSTLIB} ${CMAKE_CURRENT_SOURCE_DIR})
target_link_libraries(i1pro2_dual_test PRIVATE instlib)

# The i1Pro 2's start-up calibration, normal and dual (4.3.58, item 40): the
# real i1pro_imp_calibrate on the fake USB layer
# (tests/test_i1pro2_dual_startup_calibration.py); with "wl", the wavelength
# report (4.3.59, tests/test_i1pro2_wavelength_report.py).
add_executable(i1pro2_startcal_test EXCLUDE_FROM_ALL
  ${CMAKE_CURRENT_SOURCE_DIR}/tests/i1pro2_startcal_test.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_dualscan.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_stubs.c
  ${INSTLIB}/alphix.c
)
target_include_directories(i1pro2_startcal_test PRIVATE
  ${INSTLIB} ${CMAKE_CURRENT_SOURCE_DIR})
target_link_libraries(i1pro2_startcal_test PRIVATE instlib)

# The i1Pro 2 dual scan on the i1iO 2 table (2026-11-18): the dual row and the
# table's dual tile through the real driver on the fake USB layer
# (tests/i1io_table/test_dual_helper_wire.py).
add_executable(i1io_table_dual_test EXCLUDE_FROM_ALL
  ${CMAKE_CURRENT_SOURCE_DIR}/tests/i1io_table_dual_test.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_dualscan.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_stubs.c
  ${INSTLIB}/alphix.c
)
target_include_directories(i1io_table_dual_test PRIVATE
  ${INSTLIB} ${CMAKE_CURRENT_SOURCE_DIR})
target_link_libraries(i1io_table_dual_test PRIVATE instlib)

# 4.3.52: the lights Beta inside a dual scan, the blue before the return
# pass and the user's quiet time (tests/test_i1pro2_dual_blue_and_quiet_time.py);
# with -DCQ_V4351_I1PRO_DIR=<folder with 4.3.51's i1pro.c / i1pro_imp.c /
# i1pro_imp.h> the same lives against that driver (CQ_V4351: nothing new asked).
add_executable(i1pro2_dual_lights_test EXCLUDE_FROM_ALL
  ${CMAKE_CURRENT_SOURCE_DIR}/tests/i1pro2_dual_lights_test.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_dualscan.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_stubs.c
  ${INSTLIB}/alphix.c
)
target_include_directories(i1pro2_dual_lights_test PRIVATE
  ${INSTLIB} ${CMAKE_CURRENT_SOURCE_DIR})
target_link_libraries(i1pro2_dual_lights_test PRIVATE instlib)
if(CQ_V4351_I1PRO_DIR)
  set(_cq_v51_sources ${INSTLIB_SOURCES})
  list(REMOVE_ITEM _cq_v51_sources "${INSTLIB}/i1pro.c" "${INSTLIB}/i1pro_imp.c")
  add_library(instlib_v4351_i1pro STATIC EXCLUDE_FROM_ALL ${_cq_v51_sources}
    "${CQ_V4351_I1PRO_DIR}/i1pro.c" "${CQ_V4351_I1PRO_DIR}/i1pro_imp.c"
    ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_utf_compat.c)
  get_target_property(_cq_defs51 instlib COMPILE_DEFINITIONS)
  get_target_property(_cq_idefs51 instlib INTERFACE_COMPILE_DEFINITIONS)
  get_target_property(_cq_opts51 instlib COMPILE_OPTIONS)
  target_compile_definitions(instlib_v4351_i1pro PUBLIC ${_cq_defs51} ${_cq_idefs51})
  if(_cq_opts51)
    target_compile_options(instlib_v4351_i1pro PRIVATE ${_cq_opts51})
  endif()
  target_include_directories(instlib_v4351_i1pro BEFORE PUBLIC
    "${CQ_V4351_I1PRO_DIR}")
  target_include_directories(instlib_v4351_i1pro PUBLIC
    ${INSTLIB} ${CMAKE_CURRENT_SOURCE_DIR})
  add_executable(i1pro2_dual_lights_test_v4351 EXCLUDE_FROM_ALL
    ${CMAKE_CURRENT_SOURCE_DIR}/tests/i1pro2_dual_lights_test.c
    ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_dualscan.c
    ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_stubs.c
    ${INSTLIB}/alphix.c
  )
  target_compile_definitions(i1pro2_dual_lights_test_v4351 PRIVATE CQ_V4351)
  target_link_libraries(i1pro2_dual_lights_test_v4351 PRIVATE instlib_v4351_i1pro)
endif()
# 4.3.53: the waits as values (tests/test_instrument_waits.py); with
# -DCQ_V4352_I1PRO_DIR=<folder with 4.3.52's i1pro.c / i1pro_imp.c / i1pro_imp.h>
# the same lives against that driver (CQ_V4352: nothing new asked).
if(CQ_V4352_I1PRO_DIR)
  set(_cq_v52_sources ${INSTLIB_SOURCES})
  list(REMOVE_ITEM _cq_v52_sources "${INSTLIB}/i1pro.c" "${INSTLIB}/i1pro_imp.c")
  add_library(instlib_v4352_i1pro STATIC EXCLUDE_FROM_ALL ${_cq_v52_sources}
    "${CQ_V4352_I1PRO_DIR}/i1pro.c" "${CQ_V4352_I1PRO_DIR}/i1pro_imp.c"
    ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_utf_compat.c)
  get_target_property(_cq_defs52 instlib COMPILE_DEFINITIONS)
  get_target_property(_cq_idefs52 instlib INTERFACE_COMPILE_DEFINITIONS)
  get_target_property(_cq_opts52 instlib COMPILE_OPTIONS)
  target_compile_definitions(instlib_v4352_i1pro PUBLIC ${_cq_defs52} ${_cq_idefs52})
  if(_cq_opts52)
    target_compile_options(instlib_v4352_i1pro PRIVATE ${_cq_opts52})
  endif()
  target_include_directories(instlib_v4352_i1pro BEFORE PUBLIC
    "${CQ_V4352_I1PRO_DIR}")
  target_include_directories(instlib_v4352_i1pro PUBLIC
    ${INSTLIB} ${CMAKE_CURRENT_SOURCE_DIR})
  add_executable(i1pro2_dual_lights_test_v4352 EXCLUDE_FROM_ALL
    ${CMAKE_CURRENT_SOURCE_DIR}/tests/i1pro2_dual_lights_test.c
    ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_dualscan.c
    ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_stubs.c
    ${INSTLIB}/alphix.c
  )
  target_compile_definitions(i1pro2_dual_lights_test_v4352 PRIVATE CQ_V4352)
  target_link_libraries(i1pro2_dual_lights_test_v4352 PRIVATE instlib_v4352_i1pro)
endif()

# Item 43 steps 2-3 (2026-11-24): the spot session (--spot-session) and the
# chart's patch-by-patch reader, both as the REAL helper (compiled with
# CQ_FAKE_USB_TEST: its main is cq_helper_main, its instrument the test's)
# through the real i1Pro 2 driver on a fake USB layer
# (tests/test_spot_session_wire.py). Never part of a shipped build.
add_executable(spot_session_wire_test EXCLUDE_FROM_ALL
  ${CMAKE_CURRENT_SOURCE_DIR}/tests/spot_session_wire_test.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_chartread.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_json.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_margin.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_replay.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_dualscan.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_cal.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_stubs.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_usbwatch.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_tablescan.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_presswait.c
  ${INSTLIB}/alphix.c
)
target_compile_definitions(spot_session_wire_test PRIVATE CQ_FAKE_USB_TEST)
target_include_directories(spot_session_wire_test PRIVATE
  ${INSTLIB} ${CMAKE_CURRENT_SOURCE_DIR})
target_link_libraries(spot_session_wire_test PRIVATE instlib)

# 4.3.72 (helper 2026-11-29a): the i1Pro 2 dual scan by hand in strips, as
# the REAL helper through the real i1Pro 2 driver on a fake USB layer with a
# ruler stream and a button (tests/test_dual_strip_stop_in_the_wait.py).
# Never part of a shipped build.
add_executable(dual_strip_wire_test EXCLUDE_FROM_ALL
  ${CMAKE_CURRENT_SOURCE_DIR}/tests/dual_strip_wire_test.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_chartread.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_json.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_margin.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_replay.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_dualscan.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_cal.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_stubs.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_usbwatch.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_tablescan.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_presswait.c
  ${INSTLIB}/alphix.c
)
target_compile_definitions(dual_strip_wire_test PRIVATE CQ_FAKE_USB_TEST)
target_include_directories(dual_strip_wire_test PRIVATE
  ${INSTLIB} ${CMAKE_CURRENT_SOURCE_DIR})
target_link_libraries(dual_strip_wire_test PRIVATE instlib)

# 2026-12-29: the helper with its replay instrument reading a patch of a chart
# as an i1Pro 2 dual spot does, a lamp and a UV reading (LAMP / UV lines of the
# replay script). For tests/test_4435_a_strip_completed_patch_by_patch.py and
# the on-screen drivers. Never part of a shipped build: the shipped helper is
# compiled without CQ_REPLAY_DUAL_SPOTS.
add_executable(chartread_replay_dual_spots EXCLUDE_FROM_ALL
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_chartread.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_json.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_margin.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_replay.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_dualscan.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_cal.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_stubs.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_usbwatch.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_tablescan.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_presswait.c
  ${INSTLIB}/alphix.c
)
target_include_directories(chartread_replay_dual_spots PRIVATE
  ${INSTLIB} ${CMAKE_CURRENT_SOURCE_DIR})
target_link_libraries(chartread_replay_dual_spots PRIVATE instlib)
target_compile_definitions(chartread_replay_dual_spots PRIVATE CQ_REPLAY_DUAL_SPOTS)

# 4.3.126: ArgyllCMS's own, unchanged chartread with a simulated instrument
# (tests/test_4426_stock_esc_keeps_readings.py). Never part of a shipped build.
add_executable(stock_chartread_sim EXCLUDE_FROM_ALL
  ${CMAKE_CURRENT_SOURCE_DIR}/tests/stock_chartread_sim.c
  ${CMAKE_CURRENT_SOURCE_DIR}/chromiq_stubs.c
  ${INSTLIB}/alphix.c
)
target_include_directories(stock_chartread_sim PRIVATE
  ${INSTLIB} ${CMAKE_CURRENT_SOURCE_DIR})
target_link_libraries(stock_chartread_sim PRIVATE instlib)

set(_cq_link_targets chromiq-chartread i1pro2_lights_test i1pro3_lights_test
    i1pro3_conditions_test i1io_table_scan_test)
list(APPEND _cq_link_targets i1pro2_lights_modes_test i1pro3_lights_modes_test)
list(APPEND _cq_link_targets i1pro2_dual_test i1io_table_dual_test i1pro2_dual_lights_test)
list(APPEND _cq_link_targets i1pro2_startcal_test spot_session_wire_test dual_strip_wire_test)
list(APPEND _cq_link_targets i1pro_ruler_scan_test i1pro3_ruler_test strip_light_test)
list(APPEND _cq_link_targets stock_chartread_sim chartread_replay_dual_spots)
list(APPEND _cq_link_targets i1pro2_lights_modes_test_watched
     i1pro3_lights_modes_test_watched i1pro_ruler_scan_test_watched
     usb_failure_detail_test)
if(CQ_BASE_I1PRO_DIR)
  list(APPEND _cq_link_targets i1pro_ruler_scan_test_base)
endif()
if(CQ_V4334_I1PRO_DIR)
  list(APPEND _cq_link_targets i1pro2_lights_modes_test_v4334
       i1pro3_lights_modes_test_v4334)
endif()
if(CQ_V4333_I1PRO_DIR)
  list(APPEND _cq_link_targets i1pro2_lights_modes_test_v4333)
endif()
if(CQ_V4336_I1PRO_DIR)
  list(APPEND _cq_link_targets i1pro2_lights_modes_test_v4336)
endif()
if(CQ_V4351_I1PRO_DIR)
  list(APPEND _cq_link_targets i1pro2_dual_lights_test_v4351)
endif()
if(CQ_V4352_I1PRO_DIR)
  list(APPEND _cq_link_targets i1pro2_dual_lights_test_v4352)
endif()
if(CQ_UPSTREAM_I1PRO_DIR)
  list(APPEND _cq_link_targets i1pro2_lights_test_upstream
       i1pro3_lights_test_upstream)
endif()
foreach(_tgt ${_cq_link_targets})
if(APPLE)
  # Makefile.OSX LINKFLAGSDEF, verbatim.
  target_link_libraries(${_tgt} PRIVATE
    "-framework Carbon" "-framework Cocoa" "-framework IOKit"
    "-framework CoreFoundation" "-framework AudioToolbox" "-framework AppKit"
    m)
elseif(WIN32)
  target_link_libraries(${_tgt} PRIVATE
    winmm setupapi ws2_32 gdi32 user32 advapi32 shell32 ole32)
else()
  find_package(Threads REQUIRED)
  target_link_libraries(${_tgt} PRIVATE Threads::Threads m rt)
endif()
endforeach()
