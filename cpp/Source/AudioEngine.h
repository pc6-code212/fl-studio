#pragma once

#include <JuceHeader.h>

/**
    The audio core of the DAW.

    Owns a built-in polyphonic synthesiser (so the app is playable immediately),
    the shared MidiKeyboardState used by the on-screen keyboard, and an optional
    hosted VST3 plugin that replaces the built-in synth on the master channel.
*/
class AudioEngine
{
public:
    AudioEngine();

    void prepare(double sampleRate, int blockSize);
    void release();

    /** Render one block. The buffer is cleared and filled with stereo audio. */
    void process(juce::AudioBuffer<float>& buffer, juce::MidiBuffer& midi);

    juce::MidiKeyboardState& getKeyboardState() noexcept { return keyboardState; }

    // -- plugin hosting -----------------------------------------------------
    bool loadPlugin(const juce::File& pluginFile, juce::String& errorMessage);
    void unloadPlugin();
    juce::String getLoadedPluginName() const { return loadedPluginName; }

    void setMasterGain(float gain) noexcept { masterGain = juce::jlimit(0.0f, 1.0f, gain); }
    float getMasterGain() const noexcept { return masterGain; }

private:
    juce::Synthesiser synth;
    juce::MidiKeyboardState keyboardState;
    juce::AudioPluginFormatManager formatManager;
    std::unique_ptr<juce::AudioPluginInstance> plugin;

    juce::String loadedPluginName;
    double currentSampleRate = 48000.0;
    int currentBlockSize = 256;
    float masterGain = 0.8f;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR(AudioEngine)
};
