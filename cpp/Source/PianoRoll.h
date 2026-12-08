#pragma once

#include <JuceHeader.h>

class AudioEngine;

/** Centre panel: an empty piano-roll grid plus the playable keyboard. */
class PianoRoll : public juce::Component
{
public:
    explicit PianoRoll(AudioEngine& engineToUse);

    void paint(juce::Graphics& g) override;
    void resized() override;

private:
    AudioEngine& engine;
    juce::Label title;
    juce::MidiKeyboardComponent keyboard;
    juce::Rectangle<int> gridArea;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR(PianoRoll)
};
