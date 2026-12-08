#include "PianoRoll.h"
#include "AudioEngine.h"

PianoRoll::PianoRoll(AudioEngine& engineToUse)
    : engine(engineToUse),
      keyboard(engineToUse.getKeyboardState(),
               juce::MidiKeyboardComponent::horizontalKeyboard)
{
    title.setText("Piano Roll", juce::dontSendNotification);
    title.setFont(juce::FontOptions(16.0f, juce::Font::bold));
    title.setColour(juce::Label::textColourId, juce::Colours::white);
    addAndMakeVisible(title);

    keyboard.setAvailableRange(24, 96);
    keyboard.setKeyWidth(22.0f);
    keyboard.setWantsKeyboardFocus(true);
    keyboard.setKeyPressBaseOctave(4);
    keyboard.setColour(juce::MidiKeyboardComponent::whiteNoteColourId,
                       juce::Colour(0xffe8e8e8));
    keyboard.setColour(juce::MidiKeyboardComponent::blackNoteColourId,
                       juce::Colour(0xff15171a));
    keyboard.setColour(juce::MidiKeyboardComponent::keySeparatorLineColourId,
                       juce::Colour(0xff33373d));
    keyboard.setColour(juce::MidiKeyboardComponent::mouseOverKeyOverlayColourId,
                       juce::Colour(0x553a7bd5));
    keyboard.setColour(juce::MidiKeyboardComponent::keyDownOverlayColourId,
                       juce::Colour(0xaa3a7bd5));
    addAndMakeVisible(keyboard);
}

void PianoRoll::paint(juce::Graphics& g)
{
    g.fillAll(juce::Colour(0xff111316));

    if (gridArea.isEmpty())
        return;

    g.saveState();
    g.reduceClipRegion(gridArea);

    g.setColour(juce::Colour(0xff1c1f24));
    g.fillRect(gridArea);

    g.setColour(juce::Colour(0xff262a30));
    const int stepWidth = 28;
    for (int x = gridArea.getX(); x < gridArea.getRight(); x += stepWidth)
        g.drawVerticalLine(x, (float) gridArea.getY(), (float) gridArea.getBottom());

    g.setColour(juce::Colour(0xff1f2328));
    const int rowHeight = 14;
    for (int y = gridArea.getY(); y < gridArea.getBottom(); y += rowHeight)
        g.drawHorizontalLine(y, (float) gridArea.getX(), (float) gridArea.getRight());

    g.setColour(juce::Colours::white.withAlpha(0.35f));
    g.setFont(12.0f);
    g.drawText("Piano roll grid (sequencer coming next)",
               gridArea.reduced(12),
               juce::Justification::centredTop);

    g.restoreState();
}

void PianoRoll::resized()
{
    auto area = getLocalBounds().reduced(8);
    title.setBounds(area.removeFromTop(28));
    area.removeFromTop(6);

    keyboard.setBounds(area.removeFromBottom(140));
    area.removeFromBottom(6);
    gridArea = area;

    repaint();
}
