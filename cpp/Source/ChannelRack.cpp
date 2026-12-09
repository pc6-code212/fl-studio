#include "ChannelRack.h"
#include "AudioEngine.h"

ChannelRack::ChannelRack (StudioState& s, AudioEngine& engineToUse)
    : DawnPanel ("Channel Rack", "Pattern 1"), state (s), engine (engineToUse)
{
    showHeaderButtons (true, false);
    showCloseButton (true);
    state.addChangeListener (this);
    startTimerHz (30);
}

ChannelRack::~ChannelRack()
{
    stopTimer();
    state.removeChangeListener (this);
}

ChannelRack::Geom ChannelRack::computeGeom() const
{
    Geom g;
    g.content = getLocalBounds().withTrimmedTop (30).reduced (6);
    g.content.removeFromTop (16); // ruler

    const int n = juce::jmax (1, (int) state.channels.size());
    g.rowH = juce::jlimit (22, 40, g.content.getHeight() / n);
    g.controlW = juce::jlimit (110, 170, g.content.getWidth() / 2);
    g.stepStart = g.content.getX() + g.controlW + 8;
    const int avail = g.content.getRight() - g.stepStart - 2;
    g.stepW = juce::jmax (8, avail / 16);
    g.rowsY = g.content.getY();

    if (state.playing)
    {
        const double beatsPerSec = state.bpm / 60.0;
        const double stepPerSec = beatsPerSec * 4.0; // 16th notes
        const double t = juce::Time::getMillisecondCounterHiRes() * 0.001;
        g.playhead = (int) (std::fmod (t * stepPerSec, 16.0));
    }
    return g;
}

void ChannelRack::timerCallback()
{
    if (state.playing)
        repaint();
}

void ChannelRack::paintBody (juce::Graphics& g, juce::Rectangle<int>)
{
    auto geom = computeGeom();
    auto content = geom.content;

    // step ruler
    auto ruler = content.withY (content.getY() - 16).withHeight (16);
    g.setFont (DawnTheme::font (9.0f, true));
    for (int s = 0; s < 16; s += 4)
    {
        auto cell = juce::Rectangle<int> (geom.stepStart + s * geom.stepW, ruler.getY(),
                                          geom.stepW * 4, ruler.getHeight());
        g.setColour (DawnTheme::accent);
        g.drawText (juce::String (s + 1), cell, juce::Justification::centredLeft);
    }

    // playhead column (behind rows)
    if (geom.playhead >= 0)
    {
        g.setColour (DawnTheme::accent.withAlpha (0.10f));
        g.fillRect (geom.stepStart + geom.playhead * geom.stepW, content.getY(),
                    geom.stepW, geom.rowH * (int) state.channels.size());
    }

    g.setFont (DawnTheme::font (11.5f));

    for (int i = 0; i < (int) state.channels.size(); ++i)
    {
        auto& ch = state.channels[(size_t) i];
        auto row = juce::Rectangle<int> (content.getX(), geom.rowsY + i * geom.rowH,
                                         content.getWidth(), geom.rowH);

        if (i == state.selectedChannel)
        {
            g.setColour (DawnTheme::panel3.withAlpha (0.7f));
            g.fillRect (row);
            g.setColour (ch.colour);
            g.fillRect (row.getX(), row.getY(), 2, row.getHeight());
        }

        // LED + colour stripe
        auto led = juce::Rectangle<float> ((float) row.getX() + 8.0f,
                                           (float) row.getCentreY() - 4.0f, 8.0f, 8.0f);
        g.setColour (ch.muted ? DawnTheme::textDim.withAlpha (0.4f) : ch.colour);
        g.fillEllipse (led);

        // name
        g.setColour (ch.muted ? DawnTheme::textDim : DawnTheme::text);
        auto nameArea = row.withTrimmedLeft (22).withWidth (geom.controlW - 70);
        g.drawText (ch.name, nameArea.withHeight (row.getHeight()), juce::Justification::centredLeft);

        // M / S buttons
        auto btnY = row.getCentreY() - 7;
        auto mRect = juce::Rectangle<int> (row.getX() + geom.controlW - 44, btnY, 16, 14);
        auto sRect = juce::Rectangle<int> (row.getX() + geom.controlW - 24, btnY, 16, 14);
        auto drawBtn = [&] (juce::Rectangle<int> r, bool on, const char* lab)
        {
            g.setColour (on ? DawnTheme::red : juce::Colour (0xff2a2d31));
            g.fillRoundedRectangle (r.toFloat(), 2.0f);
            g.setColour (on ? juce::Colours::black : DawnTheme::textDim);
            g.setFont (DawnTheme::font (9.0f, true));
            g.drawText (lab, r, juce::Justification::centred);
        };
        drawBtn (mRect, ch.muted, "M");
        drawBtn (sRect, ch.solo, "S");

        // steps
        for (int s = 0; s < 16; ++s)
        {
            auto cell = juce::Rectangle<int> (geom.stepStart + s * geom.stepW,
                                              row.getY() + 4, geom.stepW - 2, row.getHeight() - 8)
                          .toFloat();
            const bool on = ch.steps[(size_t) s];
            juce::Colour base = (s % 4 == 0) ? juce::Colour (0xff2f333a) : juce::Colour (0xff25282d);
            if (on) base = ch.colour;
            g.setColour (base);
            g.fillRoundedRectangle (cell, 2.5f);
            if (on)
            {
                g.setColour (juce::Colours::white.withAlpha (0.25f));
                g.drawRoundedRectangle (cell.reduced (1.0f), 2.5f, 1.0f);
            }
        }
    }
}

void ChannelRack::resizedBody (juce::Rectangle<int>) {}

void ChannelRack::mouseDown (const juce::MouseEvent& e)
{
    auto geom = computeGeom();
    auto p = e.getPosition();

    if (! geom.content.contains (p) && p.y < geom.rowsY)
        return;

    const int idx = (p.y - geom.rowsY) / geom.rowH;
    if (idx < 0 || idx >= (int) state.channels.size())
        return;

    auto row = juce::Rectangle<int> (geom.content.getX(), geom.rowsY + idx * geom.rowH,
                                     geom.content.getWidth(), geom.rowH);
    if (! row.contains (p))
        return;

    // M / S
    auto mRect = juce::Rectangle<int> (row.getX() + geom.controlW - 44, row.getCentreY() - 7, 16, 14);
    auto sRect = juce::Rectangle<int> (row.getX() + geom.controlW - 24, row.getCentreY() - 7, 16, 14);
    if (mRect.contains (p)) { state.toggleMute (idx); return; }
    if (sRect.contains (p)) { state.toggleSolo (idx); return; }

    if (p.x >= geom.stepStart)
    {
        const int s = (p.x - geom.stepStart) / geom.stepW;
        if (s >= 0 && s < 16)
        {
            state.selectChannel (idx);
            const bool turningOn = ! state.channels[(size_t) idx].steps[(size_t) s];
            state.toggleStep (idx, s);
            if (turningOn && ! state.channels[(size_t) idx].muted)
                previewNote (60);
            return;
        }
    }

    state.selectChannel (idx);
}

void ChannelRack::previewNote (int midiNote)
{
    auto& ks = engine.getKeyboardState();
    ks.noteOn (1, midiNote, 0.8f);

    juce::Component::SafePointer<ChannelRack> safe (this);
    juce::Timer::callAfterDelay (160, [safe, midiNote]() mutable
    {
        if (safe != nullptr)
            safe->engine.getKeyboardState().noteOff (1, midiNote, 0.0f);
    });
}
