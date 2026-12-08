#include "MainComponent.h"
#include "ChannelRack.h"
#include "PianoRoll.h"
#include "Mixer.h"

MainComponent::MainComponent()
{
    setSize(1400, 860);

    title.setText("Dawn DAW", juce::dontSendNotification);
    title.setFont(juce::FontOptions(22.0f, juce::Font::bold));
    title.setColour(juce::Label::textColourId, juce::Colour(0xff3a7bd5));
    addAndMakeVisible(title);

    status.setText("Play the computer keyboard (A-L) or click the keys. Load a VST3 from the channel rack.",
                   juce::dontSendNotification);
    status.setColour(juce::Label::textColourId, juce::Colours::lightgrey);
    addAndMakeVisible(status);

    auto envSet = [](const char* name)
    {
        return juce::SystemStats::getEnvironmentVariable(name, {}).isNotEmpty();
    };

    if (! envSet("DAWN_NO_RACK"))
    {
        channelRack = std::make_unique<ChannelRack>(engine);
        addAndMakeVisible(*channelRack);
    }

    if (! envSet("DAWN_NO_PIANO"))
    {
        pianoRoll = std::make_unique<PianoRoll>(engine);
        addAndMakeVisible(*pianoRoll);
    }

    if (! envSet("DAWN_NO_MIXER"))
    {
        mixer = std::make_unique<Mixer>(engine);
        addAndMakeVisible(*mixer);
    }

    // Open the default output device and ask for a small, low-latency buffer.
    if (juce::SystemStats::getEnvironmentVariable("DAWN_NO_AUDIO", {}).isEmpty())
    {
        setAudioChannels(0, 2);

        auto setup = deviceManager.getAudioDeviceSetup();
        if (setup.bufferSize > 256)
        {
            setup.bufferSize = 256;
            deviceManager.setAudioDeviceSetup(setup, true);
        }
    }

    setWantsKeyboardFocus(true);
}

MainComponent::~MainComponent()
{
    shutdownAudio();
}

void MainComponent::prepareToPlay(int samplesPerBlockExpected, double sampleRate)
{
    engine.prepare(sampleRate, samplesPerBlockExpected);
    tempBuffer.setSize(2, samplesPerBlockExpected);
}

void MainComponent::getNextAudioBlock(const juce::AudioSourceChannelInfo& bufferToFill)
{
    bufferToFill.clearActiveBufferRegion();

    const int numSamples = bufferToFill.numSamples;
    const int numChannels = bufferToFill.buffer->getNumChannels();

    if (tempBuffer.getNumSamples() < numSamples)
        tempBuffer.setSize(2, numSamples);

    juce::AudioBuffer<float> sub(tempBuffer.getArrayOfWritePointers(),
                                 2, 0, numSamples);
    juce::MidiBuffer midi;

    engine.process(sub, midi);

    for (int ch = 0; ch < numChannels; ++ch)
        bufferToFill.buffer->copyFrom(ch,
                                      bufferToFill.startSample,
                                      sub,
                                      juce::jmin(ch, sub.getNumChannels() - 1),
                                      0,
                                      numSamples);
}

void MainComponent::releaseResources()
{
    engine.release();
}

void MainComponent::paint(juce::Graphics& g)
{
    g.fillAll(juce::Colour(0xff0b0c0e));

    g.setColour(juce::Colour(0xff1a1d21));
    g.fillRect(0, 0, getWidth(), 46);
}

void MainComponent::resized()
{
    auto area = getLocalBounds();
    auto header = area.removeFromTop(46);

    title.setBounds(header.removeFromLeft(220).reduced(16, 0));
    status.setBounds(header.reduced(8, 0));

    if (channelRack != nullptr)
        channelRack->setBounds(area.removeFromLeft(260));
    if (mixer != nullptr)
        mixer->setBounds(area.removeFromRight(240));
    if (pianoRoll != nullptr)
        pianoRoll->setBounds(area);
}
