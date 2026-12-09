#pragma once

#include <JuceHeader.h>
#include "Theme.h"
#include "DawnPanel.h"
#include "StudioState.h"

/** Channel rack: per-channel rows with mute/solo and a 16-step sequencer. */
class ChannelRack : public DawnPanel,
                    private juce::ChangeListener,
                    private juce::Timer
{
public:
    explicit ChannelRack (StudioState& s);
    ~ChannelRack() override;

    void mouseDown (const juce::MouseEvent& e) override;

protected:
    void paintBody (juce::Graphics& g, juce::Rectangle<int> area) override;
    void resizedBody (juce::Rectangle<int> area) override;

private:
    void changeListenerCallback (juce::ChangeBroadcaster*) override { repaint(); }
    void timerCallback() override;

    struct Geom
    {
        juce::Rectangle<int> content;
        int rowH = 30;
        int controlW = 150;
        int stepW = 20;
        int stepStart = 0;
        int rowsY = 0;
        int playhead = -1;
    };
    Geom computeGeom() const;

    StudioState& state;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR (ChannelRack)
};
