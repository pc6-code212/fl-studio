#pragma once

#include <JuceHeader.h>
#include <array>
#include <vector>

/** One row in the channel rack / one lane in the playlist. */
struct RackChannel
{
    juce::String name;
    juce::Colour colour;
    std::array<bool, 16> steps {};
    bool muted = false;
    bool solo = false;
    int  volume = 80;   // 0..100
    int  pan = 50;      // 0..100 (centre 50)
    int  mixer = 1;     // mixer strip number
};

/**
    Shared UI model for the whole studio window.  Mirrors the native app's
    `store` object: transport + pattern state + the channel list.  Any change
    calls sendChangeMessage() so panels can repaint.
*/
class StudioState : public juce::ChangeBroadcaster
{
public:
    StudioState()
    {
        auto add = [this] (const char* n, juce::uint32 c)
        {
            RackChannel ch;
            ch.name = n;
            ch.colour = juce::Colour (c);
            ch.mixer = (int) channels.size() + 1;
            channels.push_back (ch);
        };

        add ("Kick",     0xffd0574c);
        add ("Clap",     0xffd98a3d);
        add ("Hat",      0xffd8c049);
        add ("Snare",    0xff8fb54a);
        add ("808 Bass", 0xff4aa6a0);
        add ("Lead",     0xff5a8fd6);
        add ("Pad",      0xff8a6fd0);
        add ("FX Riser", 0xffc05fa8);

        // A little starter beat so the grid isn't empty.
        for (int s = 0; s < 16; s += 4) channels[0].steps[(size_t) s] = true; // kick
        channels[1].steps[4] = channels[1].steps[12] = true;                  // clap
        for (int s = 0; s < 16; s += 2) channels[2].steps[(size_t) s] = true; // hats
        channels[3].steps[4] = channels[3].steps[12] = true;                  // snare
        channels[4].steps[0] = channels[4].steps[6] = channels[4].steps[10] = true;
        channels[5].steps[2] = channels[5].steps[7] = channels[5].steps[11] = channels[5].steps[14] = true;
    }

    void notify() { sendChangeMessage(); }

    // -- transport -----------------------------------------------------------
    int  bpm = 140;
    int  swing = 0;
    bool playing = false;
    bool recording = false;
    bool songMode = false;
    bool keyboardPiano = true;

    // -- pattern -------------------------------------------------------------
    int patternNumber = 1;
    juce::String patternName { "Intro" };

    // -- master --------------------------------------------------------------
    float masterVolume = 0.82f;

    // -- channels ------------------------------------------------------------
    std::vector<RackChannel> channels;
    int selectedChannel = 0;

    int numSteps = 16;

    // -- panel visibility toggles (rack, piano, playlist, mixer) --------------
    std::array<bool, 4> showPanel { true, true, true, true };

    // -- helpers -------------------------------------------------------------
    void togglePanel (int i)
    {
        if (i >= 0 && i < (int) showPanel.size())
        {
            showPanel[(size_t) i] = ! showPanel[(size_t) i];
            notify();
        }
    }

    void toggleStep (int ch, int step)
    {
        if (ch < 0 || ch >= (int) channels.size() || step < 0 || step >= 16)
            return;
        auto& s = channels[(size_t) ch].steps[(size_t) step];
        s = ! s;
        notify();
    }

    void selectChannel (int ch)
    {
        selectedChannel = juce::jlimit (0, (int) channels.size() - 1, ch);
        notify();
    }

    void toggleMute (int ch) { if (valid (ch)) { channels[(size_t) ch].muted = ! channels[(size_t) ch].muted; notify(); } }
    void toggleSolo (int ch) { if (valid (ch)) { channels[(size_t) ch].solo  = ! channels[(size_t) ch].solo;  notify(); } }

    bool valid (int ch) const { return ch >= 0 && ch < (int) channels.size(); }
};
