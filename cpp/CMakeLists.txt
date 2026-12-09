cmake_minimum_required(VERSION 3.22)

project(DawnDAW VERSION 0.1.0 LANGUAGES C CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_OSX_DEPLOYMENT_TARGET "10.13" CACHE STRING "")

# --- JUCE -------------------------------------------------------------------
# Use a local checkout with -DJUCE_DIR=... , otherwise fetch a pinned release.
include(FetchContent)

if(JUCE_DIR)
    add_subdirectory("${JUCE_DIR}" JUCE)
elseif(NOT TARGET juce::juce_core)
    FetchContent_Declare(
        JUCE
        GIT_REPOSITORY https://github.com/juce-framework/JUCE.git
        GIT_TAG        9.0.7
        GIT_SHALLOW    TRUE
    )
    FetchContent_MakeAvailable(JUCE)
endif()

# --- app --------------------------------------------------------------------
juce_add_gui_app(DawnDAW
    PRODUCT_NAME "Dawn DAW"
    COMPANY_NAME "Dawn"
    BUNDLE_ID    "com.dawn.daw"
)

juce_generate_juce_header(DawnDAW)

target_sources(DawnDAW PRIVATE
    Source/Main.cpp
    Source/MainComponent.cpp
    Source/AudioEngine.cpp
    Source/BrowserPanel.cpp
    Source/ChannelRack.cpp
    Source/PianoRoll.cpp
    Source/Mixer.cpp
)

if(MSVC)
    target_compile_options(DawnDAW PRIVATE /utf-8)
endif()

target_compile_definitions(DawnDAW PRIVATE
    JUCE_WEB_BROWSER=0
    JUCE_USE_CURL=0
    JUCE_PLUGINHOST_VST3=1
    JUCE_PLUGINHOST_VST=0
    JUCE_PLUGINHOST_AU=0
    JUCE_DISPLAY_SPLASH_SCREEN=0
    JUCE_APPLICATION_NAME_STRING="$<TARGET_PROPERTY:DawnDAW,JUCE_PRODUCT_NAME>"
    JUCE_APPLICATION_VERSION_STRING="$<TARGET_PROPERTY:DawnDAW,JUCE_VERSION>"
)

target_link_libraries(DawnDAW
    PRIVATE
        juce::juce_audio_utils
        juce::juce_audio_processors
        juce::juce_dsp
        juce::juce_gui_basics
        juce::juce_gui_extra
    PUBLIC
        juce::juce_recommended_config_flags
        juce::juce_recommended_warning_flags
)
