#pragma once

#include <JuceHeader.h>
#include <bitset>
#include "Theme.h"
#include "DawnPanel.h"
#include "StudioState.h"
#include "FlKeys.h"

class AudioEngine;

/** On-screen keyboard that also prints the FL Studio typing-key labels. */
class FlKeyboard : public juce::MidiKeyboardComponent
{
public:
    explicit FlKeyboard (juce::MidiKeyboardState& state)
        : juce::MidiKeyboardComponent (state, juce::MidiKeyboardComponent::horizontalKeyboard)
    {
    }

    void drawWhiteNote (int midiNoteNumber, juce::Graphics& g, juce::Rectangle<float> area,
                        bool isDown, bool isOver, juce::Colour lineColour,
                        juce::Colour textColour) override
    {
        juce::MidiKeyboardComponent::drawWhiteNote (midiNoteNumber, g, area, isDown, isOver,
                                                    lineColour, textColour);
        drawLabel (g, midiNoteNumber, area, juce::Colours::black.withAlpha (0.55f));
    }

    void drawBlackNote (int midiNoteNumber, juce::Graphics& g, juce::Rectangle<float> area,
                        bool isDown, bool isOver, juce::Colour noteFillColour) override
    {
        juce::MidiKeyboardComponent::drawBlackNote (midiNoteNumber, g, area, isDown, isOver,
                                                    noteFillColour);
        drawLabel (g, midiNoteNumber, area, juce::Colours::white.withAlpha (0.8f));
    }

private:
    static void drawLabel (juce::Graphics& g, int note, juce::Rectangle<float> area, juce::Colour c)
    {
        const auto& labels = FlKeys::noteLabels();
        const auto it = labels.find (note);
        if (it == labels.end())
            return;

        g.setColour (c);
        g.setFont (juce::FontOptions (9.0f, juce::Font::bold));
        g.drawText (it->second, area.reduced (1.0f),
                    juce::Justification::centredBottom, false);
    }
};

/** Centre top: a piano-roll grid plus the playable FL keyboard. */
class PianoRoll : public DawnPanel,
                  private juce::Timer
{
public:
    PianoRoll (StudioState& s, AudioEngine& engineToUse);
    ~PianoRoll() override;

protected:
    void paintBody (juce::Graphics& g, juce::Rectangle<int> area) override;
    void resizedBody (juce::Rectangle<int> area) override;

private:
    void timerCallback() override;
    void updateTypingKeys();

    StudioState& state;
    AudioEngine& engine;
    FlKeyboard keyboard;
    juce::Rectangle<int> gridArea;
    std::bitset<128> typingDown;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR (PianoRoll)
};
