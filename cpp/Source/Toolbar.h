#pragma once

#include <JuceHeader.h>
#include "Theme.h"
#include "StudioState.h"
#include "DawnPanel.h"

/** Second bar: transport, tempo, pattern mode, panel toggles, master. */
class StudioToolbar : public juce::Component,
                private juce::ChangeListener
{
public:
    explicit StudioToolbar (StudioState& s) : state (s)
    {
        auto style = [this] (juce::TextButton& b, const juce::String& text)
        {
            b.setButtonText (text);
            b.setClickingTogglesState (false);
            addAndMakeVisible (b);
        };

        style (playBtn, juce::String::fromUTF8 ("\u25B6"));
        style (stopBtn, juce::String::fromUTF8 ("\u25A0"));
        style (recBtn,  juce::String::fromUTF8 ("\u25CF"));
        style (patBtn,  "PAT");
        style (songBtn, "SONG");
        style (keysBtn, "KEYS");
        style (bpmMinus, "-");
        style (bpmPlus,  "+");

        const char* names[4] = { "RACK", "PIANO", "LIST", "MIX" };
        for (int i = 0; i < 4; ++i)
            style (panelBtn[i], names[i]);

        playBtn.setColour (juce::TextButton::textColourOffId, DawnTheme::green);
        stopBtn.setColour (juce::TextButton::textColourOffId, DawnTheme::text);
        recBtn.setColour  (juce::TextButton::textColourOffId, DawnTheme::red);

        playBtn.onClick = [this] { state.playing = true;  state.recording = false; state.notify(); };
        stopBtn.onClick = [this] { state.playing = false; state.recording = false; state.notify(); };
        recBtn.onClick  = [this] { state.recording = ! state.recording; if (state.recording) state.playing = true; state.notify(); };

        bpmMinus.onClick = [this] { state.bpm = juce::jmax (20, state.bpm - 1); state.notify(); };
        bpmPlus.onClick  = [this] { state.bpm = juce::jmin (300, state.bpm + 1); state.notify(); };

        patBtn.onClick  = [this] { state.songMode = false; state.notify(); };
        songBtn.onClick = [this] { state.songMode = true;  state.notify(); };

        keysBtn.onClick = [this] { state.keyboardPiano = ! state.keyboardPiano; state.notify(); };

        for (int i = 0; i < 4; ++i)
            panelBtn[i].onClick = [this, i] { state.togglePanel (i); };

        bpmLabel.setJustificationType (juce::Justification::centred);
        bpmLabel.setColour (juce::Label::textColourId, DawnTheme::accent);
        bpmLabel.setFont (DawnTheme::font (20.0f, true));
        bpmLabel.setInterceptsMouseClicks (false, false);
        addAndMakeVisible (bpmLabel);

        master.setValue (state.masterVolume, juce::dontSendNotification);
        master.onValueChange = [this] (float v) { state.masterVolume = v; state.notify(); };
        addAndMakeVisible (master);

        addAndMakeVisible (meter);

        state.addChangeListener (this);
        refresh();
    }

    ~StudioToolbar() override { state.removeChangeListener (this); }

    void paint (juce::Graphics& g) override
    {
        auto b = getLocalBounds();
        juce::ColourGradient grad (DawnTheme::panel2.brighter (0.04f), 0.0f, 0.0f,
                                   DawnTheme::headerBot, 0.0f, (float) b.getHeight(), false);
        g.setGradientFill (grad);
        g.fillRect (b);
        g.setColour (DawnTheme::border);
        g.drawHorizontalLine (b.getBottom() - 1, 0.0f, (float) b.getWidth());
        g.setColour (DawnTheme::accent);
        g.fillRect (0, b.getBottom() - 2, b.getWidth(), 2);

        // BPM label
        g.setColour (DawnTheme::textDim);
        g.setFont (DawnTheme::font (9.0f, true));
        g.drawText ("BPM", bpmLabel.getBounds().withTrimmedTop (-14).withHeight (12),
                    juce::Justification::centred);

        // pattern read-out
        g.setColour (DawnTheme::textDim);
        g.setFont (DawnTheme::font (9.0f, true));
        g.drawText ("PATTERN  " + juce::String (state.patternNumber), patBox.withHeight (12)
                    .translated (0, -12), juce::Justification::centredLeft);

        // master label
        g.setColour (DawnTheme::textDim);
        g.setFont (DawnTheme::font (9.0f, true));
        g.drawText ("MASTER", master.getBounds().withHeight (12).translated (0, -14),
                    juce::Justification::centred);
    }

    void resized() override
    {
        auto r = getLocalBounds().reduced (10, 8);
        const int h = r.getHeight();

        // transport
        auto transport = r.removeFromLeft (3 * 34 + 6);
        auto t = transport;
        auto bh = juce::jmin (h, 40);
        auto place = [&] (juce::Component& c)
        {
            c.setBounds (t.removeFromLeft (34).withSizeKeepingCentre (32, bh));
        };
        place (playBtn); place (stopBtn); place (recBtn);
        r.removeFromLeft (8);

        // bpm cluster
        auto bpm = r.removeFromLeft (110);
        auto minus = bpm.removeFromLeft (18).withSizeKeepingCentre (18, 22);
        auto plus  = bpm.removeFromRight (18).withSizeKeepingCentre (18, 22);
        bpmMinus.setBounds (minus);
        bpmPlus.setBounds (plus);
        bpmLabel.setBounds (bpm.reduced (2, 0));
        r.removeFromLeft (8);

        // pattern mode
        auto pat = r.removeFromLeft (92);
        patBtn.setBounds (pat.removeFromLeft (46).withSizeKeepingCentre (44, 26));
        songBtn.setBounds (pat.withSizeKeepingCentre (44, 26));
        patBox = patBtn.getBounds();
        r.removeFromLeft (10);

        // right cluster
        auto right = r;
        auto keys = right.removeFromRight (56);
        keysBtn.setBounds (keys.withSizeKeepingCentre (52, 26));
        right.removeFromRight (8);

        auto mixCluster = right.removeFromRight (96);
        meter.setBounds (mixCluster.removeFromLeft (10).withSizeKeepingCentre (10, juce::jmin (h, 46)));
        mixCluster.removeFromLeft (6);
        master.setBounds (mixCluster.removeFromLeft (34).withSizeKeepingCentre (34, juce::jmin (h, 44)));
        right.removeFromRight (8);

        auto panels = right.removeFromRight (4 * 46);
        for (int i = 0; i < 4; ++i)
            panelBtn[i].setBounds (panels.removeFromLeft (46).reduced (2, 6).withSizeKeepingCentre (42, 26));
    }

private:
    void refresh()
    {
        playBtn.setToggleState (state.playing, juce::dontSendNotification);
        recBtn.setToggleState (state.recording, juce::dontSendNotification);
        patBtn.setToggleState (! state.songMode, juce::dontSendNotification);
        songBtn.setToggleState (state.songMode, juce::dontSendNotification);
        keysBtn.setToggleState (state.keyboardPiano, juce::dontSendNotification);

        bpmLabel.setText (juce::String (state.bpm), juce::dontSendNotification);

        for (int i = 0; i < 4; ++i)
            panelBtn[i].setToggleState (state.showPanel[(size_t) i], juce::dontSendNotification);

        master.setValue (state.masterVolume, juce::dontSendNotification);
        meter.setLevel (state.playing ? 0.55f + 0.25f * (float) std::abs (std::sin (
                        juce::Time::getMillisecondCounter() * 0.004)) : 0.15f);
        repaint();
    }

    void changeListenerCallback (juce::ChangeBroadcaster*) override { refresh(); }

    StudioState& state;
    juce::TextButton playBtn, stopBtn, recBtn, patBtn, songBtn, keysBtn, bpmMinus, bpmPlus;
    juce::TextButton panelBtn[4];
    juce::Label bpmLabel;
    Knob master;
    MeterBar meter { false };
    juce::Rectangle<int> patBox;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR (StudioToolbar)
};
