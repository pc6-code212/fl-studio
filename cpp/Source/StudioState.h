#pragma once

#include <JuceHeader.h>
#include <array>
#include <vector>
#include <algorithm>

/** One note in a channel's piano roll. Times are in pattern steps. */
struct PianoNote
{
    int start  = 0;   // pattern step the note begins on
    int length = 3;   // length in pattern steps (>= 1)
    int note   = 60;  // MIDI note number (0..127)
    int id     = 0;   // stable identity so drags survive re-sorting
};

/** One row in the channel rack / one lane in the playlist. */
struct RackChannel
{
    juce::String name;
    juce::Colour colour;
    std::array<bool, 16> steps {};
    std::vector<PianoNote> notes;
    bool muted = false;
    bool solo = false;
    int  volume = 80;   // 0..100
    int  pan = 50;      // 0..100 (centre 50)
    int  mixer = 1;     // mixer strip number
};

/**
    Shared UI model for the whole studio window.  Mirrors the native app's
    `store` object: transport + pattern state + the channel list.  The channel
    rack and the piano roll are two views of the same per-channel note data,
    so editing a step or a note keeps both in sync.  Any change calls
    sendChangeMessage() so panels can repaint / re-render audio.
*/
class StudioState : public juce::ChangeBroadcaster
{
public:
    // -- pattern geometry (mirrors native/models.py) -------------------------
    static constexpr int stepsPerBar   = 48;   // 16th-grid * 4 beats * 3 ticks
    static constexpr int patternBars   = 4;
    static constexpr int patternSteps  = stepsPerBar * patternBars; // 192
    static constexpr int channelSteps  = 16;
    static constexpr int stepsPerCell  = stepsPerBar / channelSteps; // 3
    static constexpr int lowestNote    = 0;    // C-1
    static constexpr int highestNote   = 127;  // G9

    StudioState()
    {
        auto add = [this] (const char* n, juce::uint32 c)
        {
            RackChannel ch;
            ch.name = n;
            ch.colour = juce::Colour (c);
            ch.mixer = (int) channels.size() + 1;
            channels.push_back (std::move (ch));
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

        for (int c = 0; c < (int) channels.size(); ++c)
            rebuildNotesFromSteps (c);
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

    bool valid (int ch) const { return ch >= 0 && ch < (int) channels.size(); }

    void selectChannel (int ch)
    {
        selectedChannel = juce::jlimit (0, juce::jmax (0, (int) channels.size() - 1), ch);
        notify();
    }

    void toggleMute (int ch) { if (valid (ch)) { channels[(size_t) ch].muted = ! channels[(size_t) ch].muted; notify(); } }
    void toggleSolo (int ch) { if (valid (ch)) { channels[(size_t) ch].solo  = ! channels[(size_t) ch].solo;  notify(); } }

    // -- note editing --------------------------------------------------------
    static juce::String midiName (int note)
    {
        static const char* names[] = { "C", "C#", "D", "D#", "E", "F",
                                       "F#", "G", "G#", "A", "A#", "B" };
        note = juce::jlimit (0, 127, note);
        return juce::String (names[note % 12]) + juce::String (note / 12 - 1);
    }

    static bool isBlackNote (int note) noexcept
    {
        const int pc = ((note % 12) + 12) % 12;
        return pc == 1 || pc == 3 || pc == 6 || pc == 8 || pc == 10;
    }

    /** Index of a note that covers this pitch/step cell, or -1. */
    int noteIndexAt (int ch, int note, int step) const
    {
        if (! valid (ch)) return -1;
        const auto& notes = channels[(size_t) ch].notes;
        for (int i = 0; i < (int) notes.size(); ++i)
            if (notes[(size_t) i].note == note
                && step >= notes[(size_t) i].start
                && step <  notes[(size_t) i].start + notes[(size_t) i].length)
                return i;
        return -1;
    }

    int addNote (int ch, int note, int start, int length)
    {
        if (! valid (ch)) return -1;
        auto& notes = channels[(size_t) ch].notes;
        PianoNote n;
        n.note  = juce::jlimit (0, 127, note);
        n.start = juce::jlimit (0, patternSteps - 1, start);
        n.length = juce::jlimit (1, patternSteps - n.start, length);
        n.id = nextNoteId++;
        const int newId = n.id;
        notes.push_back (n);
        sortNotes (ch);
        syncStepsFromNotes (ch);
        notify();
        return newId;
    }

    int indexOfNoteId (int ch, int id) const
    {
        if (! valid (ch)) return -1;
        const auto& notes = channels[(size_t) ch].notes;
        for (int i = 0; i < (int) notes.size(); ++i)
            if (notes[(size_t) i].id == id)
                return i;
        return -1;
    }

    void removeNote (int ch, int index)
    {
        if (! valid (ch)) return;
        auto& notes = channels[(size_t) ch].notes;
        if (index < 0 || index >= (int) notes.size()) return;
        notes.erase (notes.begin() + index);
        syncStepsFromNotes (ch);
        notify();
    }

    bool removeNotesAt (int ch, int note, int step)
    {
        bool removed = false;
        if (! valid (ch)) return false;
        auto& notes = channels[(size_t) ch].notes;
        for (int i = (int) notes.size() - 1; i >= 0; --i)
            if (notes[(size_t) i].note == note
                && step >= notes[(size_t) i].start
                && step <  notes[(size_t) i].start + notes[(size_t) i].length)
            {
                notes.erase (notes.begin() + i);
                removed = true;
            }
        if (removed) { syncStepsFromNotes (ch); notify(); }
        return removed;
    }

    /** Move a note to a new start step / pitch, keeping it inside the pattern. */
    void moveNote (int ch, int index, int newStart, int newNote)
    {
        if (! valid (ch)) return;
        auto& notes = channels[(size_t) ch].notes;
        if (index < 0 || index >= (int) notes.size()) return;
        auto& n = notes[(size_t) index];
        n.note  = juce::jlimit (0, 127, newNote);
        n.start = juce::jlimit (0, patternSteps - n.length, newStart);
        sortNotes (ch);
        syncStepsFromNotes (ch);
        notify();
    }

    void resizeNote (int ch, int index, int newLength)
    {
        if (! valid (ch)) return;
        auto& notes = channels[(size_t) ch].notes;
        if (index < 0 || index >= (int) notes.size()) return;
        auto& n = notes[(size_t) index];
        n.length = juce::jlimit (1, patternSteps - n.start, newLength);
        syncStepsFromNotes (ch);
        notify();
    }

    /** Set both start and length (used by piano-roll edge resizing). */
    void setNoteBounds (int ch, int index, int newStart, int newLength)
    {
        if (! valid (ch)) return;
        auto& notes = channels[(size_t) ch].notes;
        if (index < 0 || index >= (int) notes.size()) return;
        auto& n = notes[(size_t) index];
        n.start  = juce::jlimit (0, patternSteps - 1, newStart);
        n.length = juce::jlimit (1, patternSteps - n.start, newLength);
        sortNotes (ch);
        syncStepsFromNotes (ch);
        notify();
    }

    /** Flip a channel-rack step on/off. Keeps the piano-roll note list in sync. */
    void toggleStep (int ch, int step)
    {
        if (! valid (ch) || step < 0 || step >= channelSteps) return;
        auto& c = channels[(size_t) ch];
        const int start = step * stepsPerCell;
        const int end   = start + stepsPerCell;

        const bool currentlyOn = c.steps[(size_t) step];
        if (currentlyOn)
        {
            for (int i = (int) c.notes.size() - 1; i >= 0; --i)
            {
                const auto& n = c.notes[(size_t) i];
                if (n.start >= start && n.start < end)
                    c.notes.erase (c.notes.begin() + i);
            }
        }
        else if (noteIndexAt (ch, 60, start) < 0)
        {
            PianoNote n { start, stepsPerCell, 60 };
            n.id = nextNoteId++;
            c.notes.push_back (n);
            sortNotes (ch);
        }

        syncStepsFromNotes (ch);
        notify();
    }

    /** Rebuild the 16 rack steps from the note list. */
    void syncStepsFromNotes (int ch)
    {
        if (! valid (ch)) return;
        auto& c = channels[(size_t) ch];
        c.steps.fill (false);
        for (const auto& n : c.notes)
        {
            const int first = juce::jlimit (0, channelSteps - 1, n.start / stepsPerCell);
            const int lastStepPos = n.start + juce::jmax (0, n.length - 1);
            const int last = juce::jlimit (0, channelSteps - 1, lastStepPos / stepsPerCell);
            for (int s = first; s <= last; ++s)
                c.steps[(size_t) s] = true;
        }
    }

    /** Rebuild the note list from the 16 rack steps (C5 by default). */
    void rebuildNotesFromSteps (int ch, int midi = 60)
    {
        if (! valid (ch)) return;
        auto& c = channels[(size_t) ch];
        c.notes.clear();
        for (int s = 0; s < channelSteps; ++s)
            if (c.steps[(size_t) s])
            {
                PianoNote n { s * stepsPerCell, stepsPerCell, midi };
                n.id = nextNoteId++;
                c.notes.push_back (n);
            }
        sortNotes (ch);
    }

    /** Number of notes active across all (unmuted) channels. */
    int totalNoteCount() const
    {
        int total = 0;
        for (const auto& c : channels)
            total += (int) c.notes.size();
        return total;
    }

private:
    void sortNotes (int ch)
    {
        auto& notes = channels[(size_t) ch].notes;
        std::stable_sort (notes.begin(), notes.end(),
                          [] (const PianoNote& a, const PianoNote& b)
                          { return a.start < b.start; });
    }

    int nextNoteId = 1;
};
