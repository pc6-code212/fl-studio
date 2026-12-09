#include "PianoRoll.h"
#include "AudioEngine.h"

PianoRoll::PianoRoll (StudioState& s, AudioEngine& engineToUse)
    : DawnPanel ("Piano Roll", "C5  /  Z - ]"),
      state (s),
      engine (engineToUse),
      keyboard (engineToUse.getKeyboardState())
{
    showHeaderButtons (true, false);
    showCloseButton (true);

    keyboard.setAvailableRange (24, 96);
    keyboard.setKeyWidth (24.0f);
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
    addAndMakeVisible (keyboard);

    startTimerHz (100);
}

PianoRoll::~PianoRoll()
{
    stopTimer();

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
    if (foreground)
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

void PianoRoll::paintBody (juce::Graphics& g, juce::Rectangle<int>)
{
    if (gridArea.isEmpty())
        return;

    auto area = gridArea;
    g.setColour (juce::Colour (0xff1b1c1f));
    g.fillRect (area);

    const int lo = 48, hi = 84; // 3 octaves visible
    const int rows = hi - lo;
    const float rowH = (float) area.getHeight() / (float) rows;

    // key column
    const int keyW = 44;
    auto keyCol = area.removeFromLeft (keyW);

    for (int i = 0; i < rows; ++i)
    {
        const int note = hi - 1 - i;
        const int pc = note % 12;
        const bool black = (pc == 1 || pc == 3 || pc == 6 || pc == 8 || pc == 10);
        const float y = (float) area.getY() + i * rowH;

        juce::Rectangle<float> lane ((float) area.getX(), y, (float) area.getWidth(), rowH);
        g.setColour (black ? juce::Colour (0xff17181b) : juce::Colour (0xff1e2023));
        g.fillRect (lane);

        // key label
        juce::Rectangle<float> key ((float) keyCol.getX(), y, (float) keyW, rowH);
        g.setColour (black ? juce::Colour (0xff2a2c30) : juce::Colour (0xffd7d7d7));
        g.fillRect (key.reduced (0.5f, 0.0f));
        if (pc == 0)
        {
            g.setColour (black ? juce::Colours::white : juce::Colours::black);
            g.setFont (DawnTheme::font (9.0f, true));
            g.drawText ("C" + juce::String (note / 12 - 1), key, juce::Justification::centredRight);
        }
        g.setColour (DawnTheme::border.withAlpha (0.5f));
        g.drawHorizontalLine ((int) y, (float) area.getX(), (float) area.getRight());
    }

    // vertical beat lines
    g.setColour (juce::Colour (0xff2a2c30));
    const int colW = 46;
    for (int x = area.getX(); x < area.getRight(); x += colW)
        g.drawVerticalLine (x, (float) area.getY(), (float) area.getBottom());
    g.setColour (juce::Colour (0xff36393e));
    for (int x = area.getX(); x < area.getRight(); x += colW * 4)
        g.drawVerticalLine (x, (float) area.getY(), (float) area.getBottom());

    // a few sample notes
    struct Note { int start; int len; int note; juce::Colour col; };
    const Note notes[] = {
        { 0, 2, 60, state.channels[5].colour },
        { 2, 1, 63, state.channels[5].colour },
        { 3, 3, 67, state.channels[5].colour },
        { 6, 2, 65, state.channels[6].colour },
        { 8, 4, 60, state.channels[6].colour },
        { 12, 2, 64, state.channels[5].colour },
    };
    for (auto& n : notes)
    {
        const float y = (float) area.getY() + (hi - 1 - n.note) * rowH;
        juce::Rectangle<float> r ((float) area.getX() + n.start * colW + 2.0f, y + 1.0f,
                                  n.len * colW - 4.0f, rowH - 2.0f);
        g.setColour (n.col.withAlpha (0.85f));
        g.fillRoundedRectangle (r, 3.0f);
        g.setColour (n.col.brighter (0.3f));
        g.drawRoundedRectangle (r, 3.0f, 1.0f);
    }
}

void PianoRoll::resizedBody (juce::Rectangle<int> area)
{
    if (area.isEmpty())
    {
        keyboard.setVisible (false);
        gridArea = {};
        return;
    }

    keyboard.setVisible (true);
    auto a = area;
    auto kb = a.removeFromBottom (juce::jmin (150, a.getHeight() / 2));
    keyboard.setBounds (kb);
    a.removeFromBottom (6);
    gridArea = a;
    repaint();
}
