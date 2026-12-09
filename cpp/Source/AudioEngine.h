#pragma once

#include <JuceHeader.h>
#include <array>
#include <atomic>
#include <memory>
#include <vector>

/** One note in the rendered pattern (times in pattern steps). */
struct SequenceNote
{
    int   note   = 60;
    int   start  = 0;
    int   length = 3;
    float velocity = 0.8f;
};

/** An immutable snapshot of the pattern handed to the audio thread. */
struct PatternSequence
{
    std::vector<SequenceNote> notes;
    int totalSteps = 192;
};

/** Immutable decoded sample, safe to swap across the audio thread. */
struct SampleData
{
    juce::AudioBuffer<float> buffer;
    double sourceRate = 48000.0;
};

/**
    The audio core of the DAW.

    Owns a built-in polyphonic synthesiser (so the app is playable immediately),
    the shared MidiKeyboardState used by the on-screen keyboard, an optional
    hosted VST3 plugin that replaces the built-in synth on the master channel,
    and a sample-accurate pattern sequencer that plays the piano-roll notes.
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

    // -- transport / sequencer ---------------------------------------------
    /** Replace the pattern the sequencer plays (safe to call from the UI). */
    void setSequence(std::shared_ptr<const PatternSequence> seq)
    {
        sequence.store (std::move (seq));
    }
    void setPlaying(bool shouldPlay) noexcept  { playing.store (shouldPlay); }
    bool isPlaying() const noexcept           { return playing.load(); }
    void setTempo(double bpm) noexcept        { tempo.store (juce::jlimit (20.0, 300.0, bpm)); }
    double getTempo() const noexcept          { return tempo.load(); }

    // -- plugin hosting -----------------------------------------------------
    bool loadPlugin(const juce::File& pluginFile, juce::String& errorMessage);
    void unloadPlugin();
    juce::String getLoadedPluginName() const { return loadedPluginName; }

    // -- sample preview -----------------------------------------------------
    bool loadSample(const juce::File& sampleFile, juce::String& errorMessage);
    void previewSample();
    void stopSample();
    juce::String getLoadedSampleName() const { return loadedSampleName; }

    void setMasterGain(float gain) noexcept { masterGain = juce::jlimit(0.0f, 1.0f, gain); }
    float getMasterGain() const noexcept { return masterGain; }

private:
    void scheduleBlock (const PatternSequence& seq, juce::MidiBuffer& midi, int numSamples);
    void scheduleRange (const PatternSequence& seq, double from, double to,
                        double baseSample, double samplesPerStep, int numSamples,
                        juce::MidiBuffer& midi);
    void mixSample (juce::AudioBuffer<float>& buffer, int numSamples);

    juce::Synthesiser synth;
    juce::MidiKeyboardState keyboardState;
    juce::AudioPluginFormatManager formatManager;
    std::unique_ptr<juce::AudioPluginInstance> plugin;

    juce::String loadedPluginName;
    double currentSampleRate = 48000.0;
    int currentBlockSize = 256;
    float masterGain = 0.8f;

    // -- sample preview -----------------------------------------------------
    juce::AudioFormatManager sampleFormats;
    std::atomic<std::shared_ptr<const SampleData>> sampleData
        { std::shared_ptr<const SampleData>() };
    std::atomic<bool> samplePlaying { false };
    std::atomic<bool> sampleRestart { false };
    double samplePosition = 0.0;           // audio thread only
    juce::String loadedSampleName;

    // -- sequencer state ----------------------------------------------------
    std::atomic<std::shared_ptr<const PatternSequence>> sequence
        { std::shared_ptr<const PatternSequence>() };
    std::atomic<bool>   playing { false };
    std::atomic<double> tempo   { 140.0 };
    double stepPosition = 0.0;              // audio thread only
    bool wasPlaying = false;               // audio thread only
    std::array<int, 128> patternHeld {};   // audio thread only

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR(AudioEngine)
};
