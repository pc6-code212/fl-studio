#include "Mixer.h"

Mixer::Mixer (StudioState& s)
    : DawnPanel ("Mixer", "Inserts + master"), state (s)
{
    showHeaderButtons (true, false);
    showCloseButton (true);

    for (int i = 0; i < (int) state.channels.size(); ++i)
    {
        auto f = std::make_unique<juce::Slider> (juce::Slider::LinearVertical,
                                                 juce::Slider::NoTextBox);
        f->setRange (0.0, 100.0, 1.0);
        f->setValue (state.channels[(size_t) i].volume, juce::dontSendNotification);
        f->onValueChange = [this, i]
        {
            state.channels[(size_t) i].volume = (int) faders[(size_t) i]->getValue();
            state.notify();
        };
        addAndMakeVisible (*f);
        faders.push_back (std::move (f));
    }

    masterFader.setSliderStyle (juce::Slider::LinearVertical);
    masterFader.setTextBoxStyle (juce::Slider::NoTextBox, false, 0, 0);
    masterFader.setRange (0.0, 100.0, 1.0);
    masterFader.setValue (state.masterVolume * 100.0, juce::dontSendNotification);
    masterFader.onValueChange = [this]
    {
        state.masterVolume = (float) (masterFader.getValue() / 100.0);
        state.notify();
    };
    addAndMakeVisible (masterFader);

    state.addChangeListener (this);
}

Mixer::~Mixer()
{
    state.removeChangeListener (this);
}

int Mixer::stripWidth() const
{
    auto a = getLocalBounds().withTrimmedTop (30).reduced (6);
    const int n = (int) state.channels.size() + 1;
    return juce::jmax (24, a.getWidth() / juce::jmax (1, n));
}

void Mixer::changeListenerCallback (juce::ChangeBroadcaster*)
{
    for (int i = 0; i < (int) faders.size(); ++i)
        faders[(size_t) i]->setValue (state.channels[(size_t) i].volume, juce::dontSendNotification);

    masterFader.setValue (state.masterVolume * 100.0, juce::dontSendNotification);
    repaint();
}

void Mixer::resizedBody (juce::Rectangle<int> area)
{
    if (area.isEmpty())
    {
        for (auto& f : faders) f->setVisible (false);
        masterFader.setVisible (false);
        return;
    }

    for (auto& f : faders) f->setVisible (true);
    masterFader.setVisible (true);

    const int sw = juce::jmax (24, area.getWidth() / (int) (faders.size() + 1));
    int x = area.getX();

    for (auto& f : faders)
    {
        auto col = juce::Rectangle<int> (x, area.getY(), sw, area.getHeight());
        f->setBounds (col.withSizeKeepingCentre (18, area.getHeight() - 40)
                         .translated (0, 8));
        x += sw;
    }

    // master
    auto col = juce::Rectangle<int> (area.getRight() - sw, area.getY(), sw, area.getHeight());
    masterFader.setBounds (col.withSizeKeepingCentre (18, area.getHeight() - 40).translated (0, 8));
}

void Mixer::paintBody (juce::Graphics& g, juce::Rectangle<int> area)
{
    const int sw = juce::jmax (24, area.getWidth() / (int) (faders.size() + 1));
    int x = area.getX();

    auto drawStrip = [&] (int idx, const juce::String& name, juce::Colour col, int value, bool master)
    {
        auto col0 = juce::Rectangle<int> (x, area.getY(), sw, area.getHeight());
        g.setColour (master ? juce::Colour (0xff2a2d31) : DawnTheme::panelLow);
        g.fillRoundedRectangle (col0.reduced (1).toFloat(), 3.0f);

        if (master)
        {
            g.setColour (DawnTheme::accent);
            g.fillRect (col0.getX() + 2, col0.getY() + 2, col0.getWidth() - 4, 2);
        }

        g.setColour (col);
        g.setFont (DawnTheme::font (10.0f, true));
        g.drawText (name, col0.removeFromTop (18).withTrimmedTop (4),
                    juce::Justification::centredTop, true);

        g.setColour (DawnTheme::textDim);
        g.setFont (DawnTheme::font (9.0f));
        g.drawText (juce::String (value), col0.removeFromBottom (16),
                    juce::Justification::centred);
        x += sw;
    };

    for (int i = 0; i < (int) faders.size(); ++i)
    {
        auto& ch = state.channels[(size_t) i];
        drawStrip (i, ch.name, ch.colour, ch.volume, false);
    }
    drawStrip ((int) faders.size(), "Master", DawnTheme::accent,
               (int) (state.masterVolume * 100.0f), true);
}
