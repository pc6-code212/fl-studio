#pragma once

#include <JuceHeader.h>
#include "Theme.h"
#include "DawnPanel.h"

/** Left-hand browser: Packs / Files / Plugins tabs with a small tree. */
class BrowserPanel : public DawnPanel
{
public:
    BrowserPanel() : DawnPanel ("Browser", "Drag & drop")
    {
        showHeaderButtons (false, false);
        showCloseButton (false);
        setCollapsed (false);
    }

protected:
    void paintBody (juce::Graphics& g, juce::Rectangle<int> area) override
    {
        // tabs
        auto tabs = area.removeFromTop (24);
        const char* names[3] = { "Packs", "Files", "Plugins" };
        for (int i = 0; i < 3; ++i)
        {
            auto tab = tabs.removeFromLeft (tabs.getWidth() / (3 - i)).reduced (1, 0);
            const bool sel = (i == activeTab);
            g.setColour (sel ? DawnTheme::panel3 : DawnTheme::panel2);
            g.fillRoundedRectangle (tab.toFloat(), 3.0f);
            if (sel)
            {
                g.setColour (DawnTheme::accent);
                g.fillRect (tab.withHeight (2).translated (0, tab.getHeight() - 2));
            }
            g.setColour (sel ? DawnTheme::text : DawnTheme::textDim);
            g.setFont (DawnTheme::font (11.0f, sel));
            g.drawText (names[i], tab, juce::Justification::centred);
        }

        area.removeFromTop (6);

        // search
        auto search = area.removeFromTop (22);
        g.setColour (juce::Colour (0xff101114));
        g.fillRoundedRectangle (search.toFloat(), 3.0f);
        g.setColour (DawnTheme::textDim);
        g.setFont (DawnTheme::font (11.0f));
        g.drawText ("  Search...", search, juce::Justification::centredLeft);

        area.removeFromTop (8);

        // tree
        struct Row { int indent; juce::String text; bool isFolder; bool open; };
        const Row rows[] {
            { 0, "Packs", true, true },
            { 1, "Drums", true, true },
            { 2, "Kick - Deep", false, false },
            { 2, "Clap - Snap", false, false },
            { 2, "Hat - Closed", false, false },
            { 1, "Bass", true, true },
            { 2, "808 Sub", false, false },
            { 2, "Reese", false, false },
            { 1, "Synths", true, false },
            { 0, "Projects", true, false },
            { 0, "Recent", true, false },
        };

        g.setFont (DawnTheme::font (11.5f));
        for (auto& row : rows)
        {
            auto line = area.removeFromTop (20);
            if (line.getBottom() > getHeight()) break;

            const int x = line.getX() + 4 + row.indent * 14;

            if (row.isFolder)
            {
                g.setColour (DawnTheme::accent.withAlpha (0.85f));
                g.setFont (DawnTheme::font (11.0f, true));
                g.drawText (juce::String::fromUTF8 (row.open ? "\u25BE" : "\u25B8"),
                            x, line.getY(), 12, line.getHeight(), juce::Justification::centredLeft);
                g.setColour (DawnTheme::text);
                g.drawText (row.text, x + 14, line.getY(), line.getWidth() - 40, line.getHeight(),
                            juce::Justification::centredLeft);
            }
            else
            {
                g.setColour (DawnTheme::textDim);
                g.fillEllipse ((float) (x + 6), (float) line.getCentreY() - 2.0f, 4.0f, 4.0f);
                g.drawText (row.text, x + 16, line.getY(), line.getWidth() - 40, line.getHeight(),
                            juce::Justification::centredLeft);
            }
            g.setFont (DawnTheme::font (11.5f));
        }
    }

    void resizedBody (juce::Rectangle<int>) override {}

private:
    int activeTab = 0;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR (BrowserPanel)
};
