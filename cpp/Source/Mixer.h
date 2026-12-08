#pragma once

#include <JuceHeader.h>

class AudioEngine;

/** Right-hand mixer: channel strips and a master fader. */
class Mixer : public juce::Component
{
public:
    explicit Mixer(AudioEngine& engineToUse);

    void paint(juce::Graphics& g) override;
    void resized() override;

private:
    AudioEngine& engine;
    juce::Label title;
    juce::Slider masterFader;
    juce::Slider channelFader;
    juce::Label masterLabel;
    juce::Label channelLabel;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR(Mixer)
};
