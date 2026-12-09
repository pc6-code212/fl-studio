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
    explicit FlKeyboard (juce::MidiKeyboardState& stateToUse)
        : juce::MidiKeyboardComponent (stateToUse, juce::MidiKeyboardComponent::horizontalKeyboard)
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

/**
    The scrollable, editable piano-roll grid.

    Draws the note lanes + on-left key strip and handles all interaction:
    click keys to audition, click empty lanes to draw notes, drag notes to move,
    drag their edges to resize, right/double-click to delete, wheel to scroll and
    ctrl/alt-wheel to zoom.  Notes come straight from StudioState so the channel
    rack and playlist stay in sync.
*/
class PianoRollCanvas : public juce::Component,
                        public juce::ScrollBar::Listener,
                        private juce::Timer
{
public:
    PianoRollCanvas (StudioState& s, AudioEngine& engineToUse);
    ~PianoRollCanvas() override;

    void paint (juce::Graphics& g) override;
    void resized() override;
    void mouseDown (const juce::MouseEvent& e) override;
    void mouseDrag (const juce::MouseEvent& e) override;
    void mouseUp (const juce::MouseEvent& e) override;
    void mouseMove (const juce::MouseEvent& e) override;
    void mouseDoubleClick (const juce::MouseEvent& e) override;
    void mouseWheelMove (const juce::MouseEvent& e, const juce::MouseWheelDetails& wheel) override;
    bool keyPressed (const juce::KeyPress& key) override;

    void refresh() { repaint(); }

    // -- zoom / snap --------------------------------------------------------
    void setSnapOn (bool on)          { snapOn = on; repaint(); }
    bool isSnapOn() const noexcept    { return snapOn; }
    void setSnapDivision (int steps)  { snapDivision = juce::jmax (1, steps); repaint(); }
    int  getSnapDivision() const      { return snapDivision; }
    void setStepWidth (float w)       { stepW = juce::jlimit (4.0f, 44.0f, w); resetScrollRanges(); }
    float getStepWidth() const        { return stepW; }
    void setRowHeight (float h)       { rowH = juce::jlimit (10.0f, 34.0f, h); resetScrollRanges(); }
    void zoomH (float factor, float focusX = -1.0f);
    void zoomV (float factor);
    void centerOnNote (int note);
    void scrollToStart()              { scrollX = 0.0f; resetScrollRanges(); }

private:
    enum class Drag { none, audition, move, resizeLeft, resizeRight };
    struct Layout
    {
        juce::Rectangle<int> ruler, keys, lane;
    };

    Layout layoutAreas() const;
    int    snapSteps() const;
    int    snapRound (int step) const;
    int    snapFloor (int step) const;
    int    noteForY (int y) const;
    int    rowForY (int y) const;
    double stepForX (int x) const;
    int    indexAt (int note, int step) const;
    juce::Rectangle<float> noteRect (const PianoNote& n, const Layout& l) const;

    void timerCallback() override;
    void scrollBarMoved (juce::ScrollBar* bar, double newRangeStart) override;
    void updateScrollBars();
    void resetScrollRanges();
    void auditionOn (int note);
    void auditionOff();
    void deleteAt (const juce::MouseEvent& e);

    StudioState& state;
    AudioEngine& engine;

    juce::ScrollBar hbar { false };
    juce::ScrollBar vbar { true };

    float stepW = 12.0f;
    float rowH  = 18.0f;
    float scrollX = 0.0f;
    float scrollY = 0.0f;

    bool snapOn = true;
    int  snapDivision = 16;

    Drag dragMode = Drag::none;
    int  dragId = -1;
    int  dragStart = 0;
    int  dragLength = 0;
    int  dragOffset = 0;

    int  auditionNote = -1;
    int  selectedId = -1;

    double playhead = -1.0;
    double playStartMs = -1.0;

    static constexpr int keyWidth = 56;
    static constexpr int rulerHeight = 22;
    static constexpr int barLength = 48;   // steps per bar
    static constexpr int beatLength = 12;  // steps per beat

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR (PianoRollCanvas)
};

/** Centre top: a piano-roll grid plus the playable FL keyboard. */
class PianoRoll : public DawnPanel,
                  private juce::ChangeListener,
                  private juce::Timer
{
public:
    PianoRoll (StudioState& s, AudioEngine& engineToUse);
    ~PianoRoll() override;

protected:
    void paintBody (juce::Graphics& g, juce::Rectangle<int> area) override;
    void resizedBody (juce::Rectangle<int> area) override;

private:
    void changeListenerCallback (juce::ChangeBroadcaster*) override;
    void timerCallback() override;
    void updateTypingKeys();
    void updateChannelTitle();

    StudioState& state;
    AudioEngine& engine;
    std::bitset<128> typingDown;

    juce::TextButton magnetBtn { "MAG" };
    juce::TextButton zoomInBtn { "+" };
    juce::TextButton zoomOutBtn { "-" };
    juce::ComboBox snapBox;
    juce::Label hint;

    PianoRollCanvas canvas;
    FlKeyboard keyboard;
    bool centered = false;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR (PianoRoll)
};
