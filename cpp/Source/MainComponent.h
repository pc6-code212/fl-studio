#pragma once

#include <JuceHeader.h>
#include "AudioEngine.h"

class ChannelRack;
class PianoRoll;
class Mixer;

/** Root UI: header + channel rack | piano roll | mixer. Owns the audio engine. */
class MainComponent : public juce::AudioAppComponent
{
public:
    MainComponent();
    ~MainComponent() override;

    void prepareToPlay(int samplesPerBlockExpected, double sampleRate) override;
    void getNextAudioBlock(const juce::AudioSourceChannelInfo& bufferToFill) override;
    void releaseResources() override;

    void paint(juce::Graphics& g) override;
    void resized() override;

private:
    AudioEngine engine;

    juce::Label title;
    juce::Label status;

    std::unique_ptr<ChannelRack> channelRack;
    std::unique_ptr<PianoRoll> pianoRoll;
    std::unique_ptr<Mixer> mixer;

    juce::AudioBuffer<float> tempBuffer;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR(MainComponent)
};
