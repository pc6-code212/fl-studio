#pragma once

#include <JuceHeader.h>
#include "Theme.h"
#include "DawnPanel.h"
#include "StudioState.h"

/** Bottom centre: playlist lanes with clip blocks. */
class PlaylistPanel : public DawnPanel,
                      private juce::ChangeListener
{
public:
    explicit PlaylistPanel (StudioState& s) : DawnPanel ("Playlist", "Arrangement"), state (s)
    {
        showHeaderButtons (false, false);
        showCloseButton (true);
        state.addChangeListener (this);
    }

    ~PlaylistPanel() override { state.removeChangeListener (this); }

protected:
    void paintBody (juce::Graphics& g, juce::Rectangle<int> area) override
    {
        const int headW = 118;
        const int rulerH = 18;

        auto ruler = area.removeFromTop (rulerH);
        auto heads = area.removeFromLeft (headW);

        // ruler
        g.setColour (DawnTheme::panelLow);
        g.fillRect (ruler);
        g.setFont (DawnTheme::font (9.0f, true));
        const int barW = 64;
        for (int x = ruler.getX(), bar = 1; x < ruler.getRight(); x += barW, ++bar)
        {
            auto cell = ruler.withX (x);
            g.setColour (DawnTheme::accent);
            g.drawVerticalLine (x, (float) ruler.getY(), (float) ruler.getBottom());
            g.setColour (DawnTheme::textDim);
            g.drawText (juce::String (bar), cell.withTrimmedLeft (4), juce::Justification::centredLeft);
        }

        const int n = juce::jmax (1, (int) state.channels.size());
        const int laneH = juce::jlimit (18, 40, area.getHeight() / n);

        // lane backgrounds
        for (int i = 0; i < n; ++i)
        {
            auto lane = juce::Rectangle<int> (area.getX(), area.getY() + i * laneH, area.getWidth(), laneH);
            g.setColour (i % 2 == 0 ? juce::Colour (0xff1c1e21) : juce::Colour (0xff191b1e));
            g.fillRect (lane);
            g.setColour (DawnTheme::border.withAlpha (0.5f));
            g.drawHorizontalLine (lane.getBottom(), (float) lane.getX(), (float) lane.getRight());

            // track header
            auto head = juce::Rectangle<int> (heads.getX(), lane.getY(), headW, laneH);
            auto& ch = state.channels[(size_t) i];
            g.setColour (ch.colour.withAlpha (i == state.selectedChannel ? 0.30f : 0.12f));
            g.fillRect (head);
            g.setColour (ch.colour);
            g.fillRect (head.getX(), head.getY(), 3, head.getHeight());
            g.setColour (DawnTheme::text);
            g.setFont (DawnTheme::font (10.5f, i == state.selectedChannel));
            g.drawText (ch.name, head.withTrimmedLeft (8), juce::Justification::centredLeft);
        }

        // beat grid over the timeline
        g.setColour (DawnTheme::border.withAlpha (0.35f));
        for (int x = area.getX() + barW; x < area.getRight(); x += barW)
            g.drawVerticalLine (x, (float) area.getY(), (float) area.getBottom());

        // clips
        struct Clip { int lane; int bar; int bars; };
        const Clip clips[] = {
            { 0, 1, 2 }, { 0, 5, 1 }, { 1, 3, 1 }, { 2, 1, 3 }, { 2, 5, 2 },
            { 3, 1, 2 }, { 4, 2, 3 }, { 5, 1, 4 }, { 6, 3, 2 }, { 7, 5, 2 },
        };

        for (auto& c : clips)
        {
            if (c.lane >= n) continue;
            auto& ch = state.channels[(size_t) c.lane];
            juce::Rectangle<int> r (area.getX() + (c.bar - 1) * barW + 2,
                                    area.getY() + c.lane * laneH + 2,
                                    c.bars * barW - 4, laneH - 4);
            g.setColour (ch.colour.withAlpha (0.75f));
            g.fillRoundedRectangle (r.toFloat(), 3.0f);
            g.setColour (ch.colour.brighter (0.35f));
            g.drawRoundedRectangle (r.toFloat(), 3.0f, 1.0f);

            // little waveform-ish ticks
            g.setColour (juce::Colours::black.withAlpha (0.25f));
            for (int x = r.getX() + 4; x < r.getRight() - 3; x += 5)
                g.drawVerticalLine (x, (float) r.getY() + 3, (float) r.getBottom() - 3);
        }
    }

    void resizedBody (juce::Rectangle<int>) override {}

private:
    void changeListenerCallback (juce::ChangeBroadcaster*) override { repaint(); }

    StudioState& state;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR (PlaylistPanel)
};
