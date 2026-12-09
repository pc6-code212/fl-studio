#pragma once

#include <JuceHeader.h>
#include <vector>
#include "Theme.h"
#include "DawnPanel.h"
#include "StudioState.h"

/** Right-hand mixer: one fader per channel plus master. */
class Mixer : public DawnPanel,
              private juce::ChangeListener
{
public:
    explicit Mixer (StudioState& s);
    ~Mixer() override;

protected:
    void paintBody (juce::Graphics& g, juce::Rectangle<int> area) override;
    void resizedBody (juce::Rectangle<int> area) override;

private:
    void changeListenerCallback (juce::ChangeBroadcaster*) override;
    int stripWidth() const;

    StudioState& state;
    std::vector<std::unique_ptr<juce::Slider>> faders;
    juce::Slider masterFader;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR (Mixer)
};
