#include "Mixer.h"
#include "AudioEngine.h"

Mixer::Mixer(AudioEngine& engineToUse) : engine(engineToUse)
{
    title.setText("Mixer", juce::dontSendNotification);
    title.setFont(juce::FontOptions(16.0f, juce::Font::bold));
    title.setColour(juce::Label::textColourId, juce::Colours::white);
    addAndMakeVisible(title);

    auto setupFader = [](juce::Slider& s)
    {
        s.setSliderStyle(juce::Slider::LinearVertical);
        s.setTextBoxStyle(juce::Slider::NoTextBox, false, 0, 0);
        s.setRange(0.0, 1.0, 0.001);
        s.setColour(juce::Slider::thumbColourId, juce::Colour(0xff3a7bd5));
        s.setColour(juce::Slider::trackColourId, juce::Colour(0xff2a2e34));
        s.setColour(juce::Slider::backgroundColourId, juce::Colour(0xff1a1d21));
    };

    setupFader(channelFader);
    channelFader.setValue(0.8, juce::dontSendNotification);
    addAndMakeVisible(channelFader);

    setupFader(masterFader);
    masterFader.setValue(engine.getMasterGain(), juce::dontSendNotification);
    masterFader.onValueChange = [this]
    {
        engine.setMasterGain((float) masterFader.getValue());
    };
    addAndMakeVisible(masterFader);

    channelLabel.setText("CH 1", juce::dontSendNotification);
    channelLabel.setJustificationType(juce::Justification::centred);
    channelLabel.setColour(juce::Label::textColourId, juce::Colours::lightgrey);
    addAndMakeVisible(channelLabel);

    masterLabel.setText("MASTER", juce::dontSendNotification);
    masterLabel.setJustificationType(juce::Justification::centred);
    masterLabel.setColour(juce::Label::textColourId, juce::Colours::white);
    addAndMakeVisible(masterLabel);
}

void Mixer::paint(juce::Graphics& g)
{
    g.fillAll(juce::Colour(0xff111316));
}

void Mixer::resized()
{
    auto area = getLocalBounds().reduced(8);
    title.setBounds(area.removeFromTop(28));
    area.removeFromTop(6);

    auto strips = area.reduced(4);
    auto stripWidth = strips.getWidth() / 2;

    auto channel = strips.removeFromLeft(stripWidth).reduced(6);
    channelLabel.setBounds(channel.removeFromBottom(22));
    channelFader.setBounds(channel);

    auto master = strips.reduced(6);
    masterLabel.setBounds(master.removeFromBottom(22));
    masterFader.setBounds(master);
}
