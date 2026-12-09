#include "PianoRoll.h"
#include "AudioEngine.h"
#include <algorithm>
#include <cmath>

namespace
{
    constexpr int kScrollBar = 12;
    constexpr int kHighest   = StudioState::highestNote; // 127
    constexpr int kTotalRows = StudioState::highestNote - StudioState::lowestNote + 1;
}

//==============================================================================
PianoRollCanvas::PianoRollCanvas (StudioState& s, AudioEngine& engineToUse)
    : state (s), engine (engineToUse)
{
    setWantsKeyboardFocus (true);
    addAndMakeVisible (hbar);
    addAndMakeVisible (vbar);

    hbar.setAutoHide (false);
    vbar.setAutoHide (false);

    hbar.addListener (this);
    vbar.addListener (this);

    startTimerHz (30);
}

PianoRollCanvas::~PianoRollCanvas()
{
    stopTimer();
    hbar.removeListener (this);
    vbar.removeListener (this);
    auditionOff();
}

void PianoRollCanvas::scrollBarMoved (juce::ScrollBar* bar, double newRangeStart)
{
    if (bar == &hbar)
        scrollX = (float) newRangeStart;
    else if (bar == &vbar)
        scrollY = (float) newRangeStart;

    repaint();
}

//==============================================================================
PianoRollCanvas::Layout PianoRollCanvas::layoutAreas() const
{
    auto b = getLocalBounds();
    b.removeFromRight (kScrollBar);
    b.removeFromBottom (kScrollBar);

    Layout l;
    l.ruler = b.removeFromTop (rulerHeight);
    l.keys  = b.removeFromLeft (keyWidth);
    l.lane  = b;
    return l;
}

int PianoRollCanvas::snapSteps() const
{
    if (! snapOn)
        return 1;
    return juce::jmax (1, (int) std::lround ((double) barLength / juce::jmax (1, snapDivision)));
}

int PianoRollCanvas::snapRound (int step) const
{
    const int s = snapSteps();
    return (int) std::lround ((double) step / (double) s) * s;
}

int PianoRollCanvas::snapFloor (int step) const
{
    const int s = snapSteps();
    const int m = ((step % s) + s) % s;
    return step - m;
}

int PianoRollCanvas::rowForY (int y) const
{
    auto l = layoutAreas();
    const int row = (int) std::floor (((float) (y - l.lane.getY()) + scrollY) / rowH);
    return juce::jlimit (0, kTotalRows - 1, row);
}

int PianoRollCanvas::noteForY (int y) const
{
    return kHighest - rowForY (y);
}

double PianoRollCanvas::stepForX (int x) const
{
    auto l = layoutAreas();
    return ((double) (x - l.lane.getX()) + (double) scrollX) / (double) stepW;
}

int PianoRollCanvas::indexAt (int note, int step) const
{
    return state.noteIndexAt (state.selectedChannel, note, step);
}

juce::Rectangle<float> PianoRollCanvas::noteRect (const PianoNote& n, const Layout& l) const
{
    const float y = (float) l.lane.getY() + ((float) (kHighest - n.note) * rowH - scrollY);
    const float x = (float) l.lane.getX() + (float) n.start * stepW - scrollX;
    const float w = (float) n.length * stepW;
    return { x, y + 1.0f, w, juce::jmax (3.0f, rowH - 2.0f) };
}

//==============================================================================
void PianoRollCanvas::resized()
{
    auto b = getLocalBounds();
    vbar.setBounds (b.removeFromRight (kScrollBar));
    hbar.setBounds (b.removeFromBottom (kScrollBar));
    updateScrollBars();
    repaint();
}

void PianoRollCanvas::resetScrollRanges()
{
    auto l = layoutAreas();
    const float maxX = juce::jmax (0.0f, (float) StudioState::patternSteps * stepW - (float) l.lane.getWidth());
    const float maxY = juce::jmax (0.0f, (float) kTotalRows * rowH - (float) l.lane.getHeight());
    scrollX = juce::jlimit (0.0f, maxX, scrollX);
    scrollY = juce::jlimit (0.0f, maxY, scrollY);
    updateScrollBars();
    repaint();
}

void PianoRollCanvas::updateScrollBars()
{
    auto l = layoutAreas();
    const float contentW = (float) StudioState::patternSteps * stepW;
    const float contentH = (float) kTotalRows * rowH;
    const float viewW = (float) juce::jmax (1, l.lane.getWidth());
    const float viewH = (float) juce::jmax (1, l.lane.getHeight());

    const float maxX = juce::jmax (0.0f, contentW - viewW);
    const float maxY = juce::jmax (0.0f, contentH - viewH);
    scrollX = juce::jlimit (0.0f, maxX, scrollX);
    scrollY = juce::jlimit (0.0f, maxY, scrollY);

    hbar.setRangeLimits (0.0, juce::jmax (1.0f, contentW));
    hbar.setCurrentRange (scrollX, juce::jmin (viewW, contentW));
    hbar.setSingleStepSize (stepW);

    vbar.setRangeLimits (0.0, juce::jmax (1.0f, contentH));
    vbar.setCurrentRange (scrollY, juce::jmin (viewH, contentH));
    vbar.setSingleStepSize (rowH);
}

//==============================================================================
void PianoRollCanvas::zoomH (float factor, float focusX)
{
    auto l = layoutAreas();
    const float oldStep = stepW;
    const float newStep = juce::jlimit (4.0f, 44.0f, stepW * factor);
    if (std::abs (oldStep - newStep) < 1.0e-4f)
        return;

    const float focus = focusX < 0.0f
                          ? (float) l.lane.getX() + (float) l.lane.getWidth() * 0.5f
                          : focusX;
    const double stepAtFocus = ((double) focus - (double) l.lane.getX() + (double) scrollX) / (double) oldStep;

    stepW = newStep;
    scrollX = (float) (stepAtFocus * (double) stepW - ((double) focus - (double) l.lane.getX()));
    resetScrollRanges();
}

void PianoRollCanvas::zoomV (float factor)
{
    auto l = layoutAreas();
    const float oldRow = rowH;
    const float newRow = juce::jlimit (10.0f, 34.0f, rowH * factor);
    if (std::abs (oldRow - newRow) < 1.0e-4f)
        return;

    const float focusY = (float) l.lane.getY() + (float) l.lane.getHeight() * 0.5f;
    const double rowAtFocus = ((double) focusY - (double) l.lane.getY() + (double) scrollY) / (double) oldRow;

    rowH = newRow;
    scrollY = (float) (rowAtFocus * (double) rowH - ((double) focusY - (double) l.lane.getY()));
    resetScrollRanges();
}

void PianoRollCanvas::centerOnNote (int note)
{
    auto l = layoutAreas();
    const int row = juce::jlimit (0, kTotalRows - 1, kHighest - note);
    scrollY = (float) row * rowH - (float) l.lane.getHeight() * 0.5f + rowH * 0.5f;
    resetScrollRanges();
}

//==============================================================================
void PianoRollCanvas::paint (juce::Graphics& g)
{
    const auto l = layoutAreas();

    g.fillAll (juce::Colour (0xff131417));
    g.setColour (juce::Colour (0xff15161a));
    g.fillRect (l.lane);
    g.fillRect (l.ruler);

    const int firstRow = juce::jlimit (0, kTotalRows - 1, (int) std::floor (scrollY / rowH));
    const int lastRow  = juce::jlimit (0, kTotalRows - 1,
                                       (int) std::ceil ((scrollY + (float) l.lane.getHeight()) / rowH));

    // -- row bands ----------------------------------------------------------
    for (int row = firstRow; row <= lastRow; ++row)
    {
        const int note = kHighest - row;
        const float y = (float) l.lane.getY() + (float) row * rowH - scrollY;
        juce::Rectangle<float> band ((float) l.lane.getX(), y,
                                     (float) l.lane.getWidth(), rowH);

        const bool black = StudioState::isBlackNote (note);
        g.setColour (black ? juce::Colour (0xff191b1e) : juce::Colour (0xff212429));
        g.fillRect (band);

        g.setColour (juce::Colour (0xff101114));
        g.drawHorizontalLine ((int) std::round (y + rowH), (float) l.lane.getX(), (float) l.lane.getRight());
    }

    // -- vertical grid ------------------------------------------------------
    const int snap = snapSteps();
    const int firstStep = juce::jmax (0, (int) std::floor (scrollX / stepW));
    const int lastStep  = juce::jmin (StudioState::patternSteps,
                                      (int) std::ceil ((scrollX + (float) l.lane.getWidth()) / stepW) + 1);

    for (int step = firstStep; step <= lastStep; ++step)
    {
        const float x = (float) l.lane.getX() + (float) step * stepW - scrollX;

        if (step % barLength == 0)
        {
            g.setColour (DawnTheme::accent.withAlpha (0.55f));
            g.drawVerticalLine ((int) std::round (x), (float) l.lane.getY(), (float) l.lane.getBottom());
        }
        else if (step % beatLength == 0)
        {
            g.setColour (juce::Colour (0xff3b4047));
            g.drawVerticalLine ((int) std::round (x), (float) l.lane.getY(), (float) l.lane.getBottom());
        }
        else if (snapOn && step % snap == 0 && (float) snap * stepW >= 8.0f)
        {
            g.setColour (juce::Colour (0xff24272c));
            g.drawVerticalLine ((int) std::round (x), (float) l.lane.getY(), (float) l.lane.getBottom());
        }
    }

    // -- notes --------------------------------------------------------------
    const int ch = state.selectedChannel;
    if (state.valid (ch))
    {
        const auto& channel = state.channels[(size_t) ch];
        const juce::Colour base = channel.muted ? channel.colour.withSaturation (0.2f)
                                                 : channel.colour;

        for (const auto& n : channel.notes)
        {
            auto r = noteRect (n, l);
            if (r.getRight() < (float) l.lane.getX() || r.getX() > (float) l.lane.getRight())
                continue;
            if (r.getBottom() < (float) l.lane.getY() || r.getY() > (float) l.lane.getBottom())
                continue;

            const bool selected = (n.id == selectedId);

            juce::ColourGradient grad (base.brighter (0.28f), r.getX(), r.getY(),
                                       base.darker (0.22f), r.getX(), r.getBottom(), false);
            g.setGradientFill (grad);
            g.fillRoundedRectangle (r, 2.5f);

            g.setColour (selected ? juce::Colours::white
                                  : juce::Colour (0xff0c0d0f).withAlpha (0.85f));
            g.drawRoundedRectangle (r.reduced (0.5f), 2.5f, selected ? 1.6f : 1.0f);

            if (selected && stepW >= 6.0f)
            {
                const float handle = juce::jmin (6.0f, juce::jmax (3.0f, r.getWidth() * 0.18f));
                g.setColour (juce::Colours::white.withAlpha (0.55f));
                g.fillRect (r.withWidth (handle).reduced (1.0f, 2.0f));
                g.fillRect (r.withTrimmedLeft (r.getWidth() - handle).reduced (1.0f, 2.0f));
            }

            if (r.getWidth() > 30.0f && rowH >= 13.0f)
            {
                g.setColour (juce::Colours::black.withAlpha (0.5f));
                g.setFont (DawnTheme::font (juce::jmin (11.0f, rowH - 5.0f), true));
                g.drawText (StudioState::midiName (n.note), r.reduced (5.0f, 0.0f),
                            juce::Justification::centredLeft, false);
            }
        }
    }

    // -- playhead -----------------------------------------------------------
    if (playhead >= 0.0)
    {
        const float x = (float) l.lane.getX() + (float) playhead * stepW - scrollX;
        if (x >= (float) l.lane.getX() && x <= (float) l.lane.getRight())
        {
            g.setColour (juce::Colours::white.withAlpha (0.85f));
            g.drawVerticalLine ((int) std::round (x), (float) l.lane.getY(), (float) l.lane.getBottom());
            g.setColour (DawnTheme::accent.withAlpha (0.35f));
            g.fillRect (x - 1.0f, (float) l.lane.getY(), 2.0f, (float) l.lane.getHeight());
        }
    }

    // -- piano keys ---------------------------------------------------------
    for (int row = firstRow; row <= lastRow; ++row)
    {
        const int note = kHighest - row;
        const float y = (float) l.keys.getY() + (float) row * rowH - scrollY;
        juce::Rectangle<float> key ((float) l.keys.getX(), y,
                                    (float) l.keys.getWidth(), rowH);

        const bool black = StudioState::isBlackNote (note);
        const bool down = engine.getKeyboardState().isNoteOn (1, note)
                          || note == auditionNote;

        if (down)
        {
            g.setColour (DawnTheme::accent);
            g.fillRect (key);
        }
        else
        {
            juce::Colour top = black ? juce::Colour (0xff34363a) : juce::Colour (0xfff0f0f0);
            juce::Colour bot = black ? juce::Colour (0xff121316) : juce::Colour (0xffcfcfcf);
            if (note % 12 == 0)
            {
                top = black ? juce::Colour (0xff3a3c40) : juce::Colour (0xffe4e4e4);
                bot = black ? juce::Colour (0xff161719) : juce::Colour (0xffc2c2c2);
            }
            juce::ColourGradient kg (top, key.getX(), key.getY(), bot, key.getX(), key.getBottom(), false);
            g.setGradientFill (kg);
            g.fillRect (key);
        }

        if (black)
        {
            g.setColour (down ? juce::Colours::black.withAlpha (0.35f)
                              : juce::Colour (0xff0c0c0d));
            g.fillRect (key.withWidth (key.getWidth() * 0.62f).reduced (0.0f, 1.0f));
        }

        g.setColour (juce::Colour (0xff0f1012));
        g.drawHorizontalLine ((int) std::round (y + rowH), (float) l.keys.getX(), (float) l.keys.getRight());

        if (note % 12 == 0)
        {
            g.setColour (down ? juce::Colours::black : juce::Colour (0xff4a4a4a));
            g.setFont (DawnTheme::font (8.5f, true));
            g.drawText (StudioState::midiName (note), key.reduced (4.0f, 0.0f),
                        juce::Justification::centredRight, false);
        }
    }

    g.setColour (juce::Colour (0xff0f1012));
    g.drawVerticalLine (l.keys.getRight() - 1, (float) l.keys.getY(), (float) l.keys.getBottom());

    // -- ruler --------------------------------------------------------------
    g.setColour (juce::Colour (0xff101114));
    g.fillRect (l.ruler);
    g.setColour (juce::Colour (0xff0f1012));
    g.drawHorizontalLine (l.ruler.getBottom() - 1, (float) l.ruler.getX(), (float) l.ruler.getRight());

    g.setFont (DawnTheme::font (9.0f, true));
    for (int step = firstStep - (firstStep % barLength); step <= lastStep; step += barLength)
    {
        if (step < 0 || step >= StudioState::patternSteps) continue;
        const float x = (float) l.lane.getX() + (float) step * stepW - scrollX;
        if (x < (float) l.lane.getX() - 2.0f || x > (float) l.ruler.getRight())
            continue;

        g.setColour (DawnTheme::accent.withAlpha (0.9f));
        g.drawVerticalLine ((int) std::round (x), (float) l.ruler.getY(), (float) l.ruler.getBottom());
        g.drawText ("Bar " + juce::String (step / barLength + 1),
                    (int) x + 4, l.ruler.getY(), 60, l.ruler.getHeight(),
                    juce::Justification::centredLeft);
    }

    // beat ticks
    g.setColour (juce::Colour (0xff2a2d31));
    for (int step = firstStep - (firstStep % beatLength); step <= lastStep; step += beatLength)
    {
        if (step < 0 || step >= StudioState::patternSteps || step % barLength == 0) continue;
        const float x = (float) l.lane.getX() + (float) step * stepW - scrollX;
        if (x < (float) l.lane.getX() || x > (float) l.ruler.getRight()) continue;
        g.drawVerticalLine ((int) std::round (x), (float) l.ruler.getHeight() - 6,
                            (float) l.ruler.getBottom());
    }
}

//==============================================================================
void PianoRollCanvas::timerCallback()
{
    if (state.playing)
    {
        if (playStartMs < 0.0)
            playStartMs = juce::Time::getMillisecondCounterHiRes();

        const double seconds = (juce::Time::getMillisecondCounterHiRes() - playStartMs) * 0.001;
        const double stepsPerSecond = ((double) state.bpm / 60.0) * 12.0;
        playhead = std::fmod (seconds * stepsPerSecond, (double) StudioState::patternSteps);
        repaint();
    }
    else if (playhead >= 0.0)
    {
        playhead = -1.0;
        playStartMs = -1.0;
        repaint();
    }
}

//==============================================================================
void PianoRollCanvas::mouseDown (const juce::MouseEvent& e)
{
    grabKeyboardFocus();

    auto l = layoutAreas();
    const auto p = e.getPosition();
    const int ch = state.selectedChannel;
    if (! state.valid (ch))
        return;

    // -- audition via the key strip ----------------------------------------
    if (l.keys.contains (p))
    {
        dragMode = Drag::audition;
        auditionOn (noteForY (p.y));
        return;
    }

    if (! l.lane.contains (p))
        return;

    // -- find a note under the pointer -------------------------------------
    int hitId = -1;
    bool nearLeft = false, nearRight = false;
    const float handle = juce::jlimit (4.0f, 8.0f, stepW * 0.6f);

    for (const auto& n : state.channels[(size_t) ch].notes)
    {
        auto r = noteRect (n, l).expanded (0.0f, 1.0f);
        if (r.contains (p.toFloat()))
        {
            hitId = n.id;
            if ((float) p.x - r.getX() <= handle)                 nearLeft = true;
            if (r.getRight() - (float) p.x <= handle)             nearRight = true;
            break;
        }
    }

    // -- right click deletes ------------------------------------------------
    if (e.mods.isPopupMenu() || e.mods.isRightButtonDown())
    {
        if (hitId >= 0)
        {
            const int idx = state.indexOfNoteId (ch, hitId);
            if (idx >= 0) state.removeNote (ch, idx);
            if (selectedId == hitId) selectedId = -1;
        }
        return;
    }

    if (hitId >= 0)
    {
        selectedId = hitId;
        const int idx = state.indexOfNoteId (ch, hitId);
        if (idx < 0) return;
        const auto& n = state.channels[(size_t) ch].notes[(size_t) idx];

        dragId = hitId;
        dragStart = n.start;
        dragLength = n.length;

        if (nearLeft && ! nearRight)
        {
            dragMode = Drag::resizeLeft;
            dragOffset = n.start + n.length; // fixed right edge
        }
        else if (nearRight)
        {
            dragMode = Drag::resizeRight;
        }
        else
        {
            dragMode = Drag::move;
            dragOffset = (int) std::floor (stepForX (p.x)) - n.start;
        }

        auditionOn (n.note);
        repaint();
        return;
    }

    // -- empty lane: draw a new note ---------------------------------------
    const int start = juce::jlimit (0, StudioState::patternSteps - 1,
                                    snapFloor ((int) std::floor (stepForX (p.x))));
    int length = juce::jmax (snapSteps(), beatLength);
    length = juce::jmin (length, StudioState::patternSteps - start);

    const int note = noteForY (p.y);
    const int newId = state.addNote (ch, note, start, length);
    if (newId > 0)
    {
        selectedId = newId;
        dragId = newId;
        dragMode = Drag::move;
        dragOffset = 0;
        dragStart = start;
        dragLength = length;
        auditionOn (note);
    }
    repaint();
}

void PianoRollCanvas::mouseDrag (const juce::MouseEvent& e)
{
    auto l = layoutAreas();
    const auto p = e.getPosition();
    const int ch = state.selectedChannel;

    if (dragMode == Drag::audition)
    {
        const int note = noteForY (p.y);
        if (note != auditionNote)
        {
            auditionOff();
            auditionOn (note);
        }
        return;
    }

    if (dragMode == Drag::none || dragId < 0 || ! state.valid (ch))
        return;

    const int idx = state.indexOfNoteId (ch, dragId);
    if (idx < 0)
    {
        dragMode = Drag::none;
        dragId = -1;
        return;
    }

    if (dragMode == Drag::move)
    {
        const int raw = (int) std::floor (stepForX (p.x));
        const int newStart = snapRound (raw - dragOffset);
        const int note = noteForY (p.y);
        state.moveNote (ch, idx, newStart, note);
    }
    else if (dragMode == Drag::resizeRight)
    {
        const int rawEnd = (int) std::floor (stepForX (p.x)) + 1;
        const int end = juce::jmax (dragStart + 1, snapRound (rawEnd));
        state.setNoteBounds (ch, idx, dragStart, end - dragStart);
    }
    else if (dragMode == Drag::resizeLeft)
    {
        const int fixedEnd = dragOffset;
        int ns = snapRound ((int) std::floor (stepForX (p.x)));
        ns = juce::jlimit (0, fixedEnd - 1, ns);
        state.setNoteBounds (ch, idx, ns, fixedEnd - ns);
    }

    juce::ignoreUnused (l);
}

void PianoRollCanvas::mouseUp (const juce::MouseEvent&)
{
    auditionOff();
    dragMode = Drag::none;
    dragId = -1;
    repaint();
}

void PianoRollCanvas::mouseMove (const juce::MouseEvent& e)
{
    auto l = layoutAreas();
    const auto p = e.getPosition();

    if (l.keys.contains (p))
    {
        setMouseCursor (juce::MouseCursor::PointingHandCursor);
        return;
    }

    if (l.lane.contains (p) && state.valid (state.selectedChannel))
    {
        const float handle = juce::jlimit (4.0f, 8.0f, stepW * 0.6f);
        for (const auto& n : state.channels[(size_t) state.selectedChannel].notes)
        {
            auto r = noteRect (n, l);
            if (r.expanded (0.0f, 1.0f).contains (p.toFloat()))
            {
                const bool edge = ((float) p.x - r.getX() <= handle)
                                  || (r.getRight() - (float) p.x <= handle);
                setMouseCursor (edge ? juce::MouseCursor::LeftRightResizeCursor
                                     : juce::MouseCursor::DraggingHandCursor);
                return;
            }
        }
        setMouseCursor (juce::MouseCursor::CrosshairCursor);
    }
    else
    {
        setMouseCursor (juce::MouseCursor::NormalCursor);
    }
}

void PianoRollCanvas::mouseDoubleClick (const juce::MouseEvent& e)
{
    auto l = layoutAreas();
    const auto p = e.getPosition();
    const int ch = state.selectedChannel;
    if (! state.valid (ch) || ! l.lane.contains (p))
        return;

    for (const auto& n : state.channels[(size_t) ch].notes)
    {
        if (noteRect (n, l).expanded (0.0f, 1.0f).contains (p.toFloat()))
        {
            const int idx = state.indexOfNoteId (ch, n.id);
            if (idx >= 0) state.removeNote (ch, idx);
            if (selectedId == n.id) selectedId = -1;
            return;
        }
    }
}

void PianoRollCanvas::mouseWheelMove (const juce::MouseEvent& e,
                                      const juce::MouseWheelDetails& wheel)
{
    const float dir = wheel.isReversed ? -1.0f : 1.0f;
    const float delta = (wheel.deltaY != 0.0f ? wheel.deltaY : wheel.deltaX) * dir;

    if (e.mods.isCtrlDown())
    {
        zoomH (delta > 0.0f ? 1.12f : 0.89f, (float) e.getPosition().x);
        return;
    }

    if (e.mods.isAltDown())
    {
        zoomV (delta > 0.0f ? 1.10f : 0.91f);
        return;
    }

    if (e.mods.isShiftDown())
        scrollX -= delta * 320.0f;
    else
        scrollY -= delta * 240.0f;

    resetScrollRanges();
}

bool PianoRollCanvas::keyPressed (const juce::KeyPress& key)
{
    const int ch = state.selectedChannel;
    if (! state.valid (ch))
        return false;

    if ((key.getKeyCode() == juce::KeyPress::deleteKey
         || key.getKeyCode() == juce::KeyPress::backspaceKey)
        && selectedId >= 0)
    {
        const int idx = state.indexOfNoteId (ch, selectedId);
        if (idx >= 0)
            state.removeNote (ch, idx);
        selectedId = -1;
        return true;
    }

    return false;
}

//==============================================================================
void PianoRollCanvas::auditionOn (int note)
{
    if (note < 0 || note > 127)
        return;
    if (auditionNote == note)
        return;
    auditionOff();
    auditionNote = note;
    engine.getKeyboardState().noteOn (1, note, 0.8f);
    repaint();
}

void PianoRollCanvas::auditionOff()
{
    if (auditionNote >= 0)
    {
        engine.getKeyboardState().noteOff (1, auditionNote, 0.0f);
        auditionNote = -1;
        repaint();
    }
}

void PianoRollCanvas::deleteAt (const juce::MouseEvent& e)
{
    auto l = layoutAreas();
    const auto p = e.getPosition();
    const int ch = state.selectedChannel;
    if (! state.valid (ch) || ! l.lane.contains (p))
        return;

    for (const auto& n : state.channels[(size_t) ch].notes)
        if (noteRect (n, l).contains (p.toFloat()))
        {
            const int idx = state.indexOfNoteId (ch, n.id);
            if (idx >= 0) state.removeNote (ch, idx);
            if (selectedId == n.id) selectedId = -1;
            return;
        }
}

//==============================================================================
PianoRoll::PianoRoll (StudioState& s, AudioEngine& engineToUse)
    : DawnPanel ("Piano Roll", "C5  /  Z - ]"),
      state (s),
      engine (engineToUse),
      canvas (s, engineToUse),
      keyboard (engineToUse.getKeyboardState())
{
    showHeaderButtons (true, false);
    showCloseButton (true);

    keyboard.setAvailableRange (24, 96);
    keyboard.setKeyWidth (22.0f);
    keyboard.setWantsKeyboardFocus (false);
    keyboard.setKeyPressBaseOctave (5);
    keyboard.clearKeyMappings(); // handled by the global typing poller

    keyboard.setColour (juce::MidiKeyboardComponent::whiteNoteColourId, DawnTheme::keyWhite);
    keyboard.setColour (juce::MidiKeyboardComponent::blackNoteColourId, DawnTheme::keyBlack);
    keyboard.setColour (juce::MidiKeyboardComponent::keySeparatorLineColourId, DawnTheme::border);
    keyboard.setColour (juce::MidiKeyboardComponent::mouseOverKeyOverlayColourId,
                        DawnTheme::accent.withAlpha (0.35f));
    keyboard.setColour (juce::MidiKeyboardComponent::keyDownOverlayColourId,
                        DawnTheme::accent.withAlpha (0.75f));
    keyboard.setColour (juce::MidiKeyboardComponent::textLabelColourId, DawnTheme::textDim);

    magnetBtn.setClickingTogglesState (true);
    magnetBtn.setToggleState (true, juce::dontSendNotification);
    magnetBtn.setTooltip ("Magnet (snap to grid)");
    magnetBtn.onClick = [this] { canvas.setSnapOn (magnetBtn.getToggleState()); };

    static const int divisions[] = { 1, 4, 8, 12, 16, 24 };
    snapBox.addItem ("Bar", 1);
    snapBox.addItem ("Beat", 2);
    snapBox.addItem ("1/2 beat", 3);
    snapBox.addItem ("1/3 beat", 4);
    snapBox.addItem ("1/4 beat", 5);
    snapBox.addItem ("1/6 beat", 6);
    snapBox.setSelectedId (5, juce::dontSendNotification);
    snapBox.onChange = [this]
    {
        const int id = juce::jlimit (1, 6, snapBox.getSelectedId());
        canvas.setSnapDivision (divisions[id - 1]);
    };

    zoomOutBtn.setTooltip ("Zoom out");
    zoomInBtn.setTooltip ("Zoom in");
    zoomOutBtn.onClick = [this] { canvas.zoomH (0.85f); canvas.zoomV (0.9f); };
    zoomInBtn.onClick  = [this] { canvas.zoomH (1.16f); canvas.zoomV (1.1f); };

    hint.setText ("Drag notes to move  -  drag edges to resize  -  right-click to delete",
                  juce::dontSendNotification);
    hint.setJustificationType (juce::Justification::centredRight);
    hint.setColour (juce::Label::textColourId, DawnTheme::textDim);
    hint.setFont (DawnTheme::font (10.0f));
    hint.setInterceptsMouseClicks (false, false);

    addAndMakeVisible (magnetBtn);
    addAndMakeVisible (snapBox);
    addAndMakeVisible (zoomOutBtn);
    addAndMakeVisible (zoomInBtn);
    addAndMakeVisible (hint);
    addAndMakeVisible (canvas);
    addAndMakeVisible (keyboard);

    state.addChangeListener (this);
    updateChannelTitle();
    startTimerHz (100);
}

PianoRoll::~PianoRoll()
{
    stopTimer();
    state.removeChangeListener (this);

    auto& ks = engine.getKeyboardState();
    for (int n = 0; n < 128; ++n)
        if (typingDown.test ((size_t) n))
            ks.noteOff (1, n, 0.0f);
}

void PianoRoll::timerCallback()
{
    updateTypingKeys();
}

void PianoRoll::updateTypingKeys()
{
    auto& ks = engine.getKeyboardState();
    const bool foreground = juce::Process::isForegroundProcess();

    std::bitset<128> wanted;
    if (foreground && state.keyboardPiano)
        for (const auto& k : FlKeys::mapping())
            if (juce::KeyPress::isKeyCurrentlyDown ((int) k.key))
                wanted.set ((size_t) FlKeys::noteForOffset (k.offset));

    for (int n = 0; n < 128; ++n)
    {
        const bool wasDown = typingDown.test ((size_t) n);
        const bool shouldBeDown = wanted.test ((size_t) n);

        if (shouldBeDown && ! wasDown)
        {
            ks.noteOn (1, n, 0.8f);
            typingDown.set ((size_t) n);
        }
        else if (! shouldBeDown && wasDown)
        {
            ks.noteOff (1, n, 0.0f);
            typingDown.reset ((size_t) n);
        }
    }
}

void PianoRoll::updateChannelTitle()
{
    const juce::String name = state.valid (state.selectedChannel)
                                ? state.channels[(size_t) state.selectedChannel].name
                                : juce::String ("-");
    setTitle ("Piano Roll  -  " + name);
    setHint (juce::String (state.channels.empty() ? 0 : (int) state.channels[(size_t) state.selectedChannel].notes.size())
             + " notes  -  " + state.patternName);
}

void PianoRoll::changeListenerCallback (juce::ChangeBroadcaster*)
{
    updateChannelTitle();
    canvas.refresh();
}

void PianoRoll::paintBody (juce::Graphics& g, juce::Rectangle<int> area)
{
    g.setColour (DawnTheme::bg);
    g.fillRect (area);
}

void PianoRoll::resizedBody (juce::Rectangle<int> area)
{
    const bool show = ! area.isEmpty();
    canvas.setVisible (show);
    keyboard.setVisible (show);
    magnetBtn.setVisible (show);
    snapBox.setVisible (show);
    zoomInBtn.setVisible (show);
    zoomOutBtn.setVisible (show);
    hint.setVisible (show);

    if (! show)
        return;

    auto a = area;

    auto toolbar = a.removeFromTop (26);
    magnetBtn.setBounds (toolbar.removeFromLeft (48).reduced (1, 2));
    toolbar.removeFromLeft (4);
    snapBox.setBounds (toolbar.removeFromLeft (104).reduced (1, 2));
    toolbar.removeFromLeft (6);
    zoomOutBtn.setBounds (toolbar.removeFromLeft (24).reduced (1, 2));
    zoomInBtn.setBounds (toolbar.removeFromLeft (24).reduced (1, 2));
    hint.setBounds (toolbar);

    a.removeFromTop (4);

    const int kbH = juce::jlimit (46, 84, a.getHeight() / 5);
    keyboard.setBounds (a.removeFromBottom (kbH));
    a.removeFromBottom (4);

    canvas.setBounds (a);

    if (! centered)
    {
        canvas.centerOnNote (60);
        centered = true;
    }
}
