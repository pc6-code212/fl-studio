#pragma once

#include <JuceHeader.h>
#include "Theme.h"

/** Top application bar: logo, menu labels, pattern read-out and CPU hint. */
class TitleBar : public juce::Component
{
public:
    TitleBar() { setInterceptsMouseClicks (false, false); }

    juce::StringArray menu { "File", "Edit", "Add", "Pattern", "View", "Options", "Tools", "Help" };

    void paint (juce::Graphics& g) override
    {
        auto b = getLocalBounds();
        juce::ColourGradient grad (juce::Colour (0xff1d1f22), 0.0f, 0.0f,
                                   juce::Colour (0xff151619), 0.0f, (float) b.getHeight(), false);
        g.setGradientFill (grad);
        g.fillRect (b);
        g.setColour (DawnTheme::border);
        g.drawHorizontalLine (b.getBottom() - 1, 0.0f, (float) b.getWidth());

        // logo
        auto logo = b.reduced (14, 0);
        auto dot = logo.removeFromLeft (18).withSizeKeepingCentre (14, 14).toFloat();
        g.setColour (DawnTheme::accent);
        g.fillEllipse (dot);
        g.setColour (juce::Colours::black.withAlpha (0.5f));
        g.fillEllipse (dot.reduced (4.0f));

        g.setColour (DawnTheme::text);
        g.setFont (DawnTheme::font (15.0f, true));
        g.drawText ("Dawn", logo.removeFromLeft (52), juce::Justification::centredLeft);
        g.setColour (DawnTheme::textDim);
        g.setFont (DawnTheme::font (11.0f, false));
        g.drawText ("STUDIO", logo.removeFromLeft (60).withTrimmedLeft (-4),
                    juce::Justification::centredLeft);

        // menu
        auto menus = b.withTrimmedLeft (150);
        g.setFont (DawnTheme::font (12.0f, false));
        for (auto& m : menu)
        {
            const int w = 26 + 7 * (int) m.length();
            g.setColour (DawnTheme::text.withAlpha (0.85f));
            g.drawText (m, menus.removeFromLeft (w), juce::Justification::centred);
        }

        // right side: pattern + CPU
        auto right = b.reduced (14, 0).removeFromRight (260);
        g.setColour (DawnTheme::textDim);
        g.setFont (DawnTheme::font (10.5f));
        g.drawText ("PATTERN", right.removeFromRight (150).removeFromLeft (70),
                    juce::Justification::centredRight);
        g.setColour (DawnTheme::accent);
        g.setFont (DawnTheme::font (12.0f, true));
        g.drawText ("01  Intro", right.removeFromRight (80).removeFromLeft (80),
                    juce::Justification::centredLeft);

        auto cpu = b.reduced (14, 0).removeFromRight (70);
        g.setColour (DawnTheme::textDim);
        g.setFont (DawnTheme::font (10.0f));
        g.drawText ("CPU", cpu.removeFromLeft (26), juce::Justification::centredLeft);
        auto bar = cpu.withSizeKeepingCentre (34, 6).toFloat();
        g.setColour (juce::Colour (0xff0c0d0f));
        g.fillRoundedRectangle (bar, 2.0f);
        g.setColour (DawnTheme::green);
        g.fillRoundedRectangle (bar.withWidth (bar.getWidth() * 0.22f), 2.0f);
    }

private:
    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR (TitleBar)
};
