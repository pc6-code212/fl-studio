#pragma once

#include <JuceHeader.h>
#include "Theme.h"

/** Bottom status strip with help text and a couple of read-outs. */
class StatusBar : public juce::Component
{
public:
    StatusBar() { setInterceptsMouseClicks (false, false); }

    juce::String message { "Typing keys:  Z - /  (lower octave)   Q - ]  (upper octave)   -   or click the piano" };
    juce::String tempo { "140.00 BPM" };
    juce::String info  { "48 kHz  /  256 samples  /  CPU 12%" };

    void paint (juce::Graphics& g) override
    {
        auto b = getLocalBounds();
        g.setColour (juce::Colour (0xff141518));
        g.fillRect (b);
        g.setColour (DawnTheme::border);
        g.drawHorizontalLine (0, 0.0f, (float) b.getWidth());

        g.setColour (DawnTheme::textDim);
        g.setFont (DawnTheme::font (11.0f));
        g.drawText (message, b.reduced (12, 0), juce::Justification::centredLeft, true);

        auto right = b.reduced (12, 0).removeFromRight (360);
        g.drawText (info, right.removeFromRight (200), juce::Justification::centredRight);
        g.setColour (DawnTheme::accent);
        g.drawText (tempo, right, juce::Justification::centredRight);
    }

private:
    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR (StatusBar)
};
