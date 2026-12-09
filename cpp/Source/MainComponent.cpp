#include "MainComponent.h"
#include "PanelWindow.h"
#include <algorithm>
#include <memory>

MainComponent::MainComponent()
{
    setSize (1440, 900);

    addAndMakeVisible (titleBar);
    addAndMakeVisible (toolbar);
    addAndMakeVisible (statusBar);
    addAndMakeVisible (browser);
    addAndMakeVisible (rack);
    addAndMakeVisible (piano);
    addAndMakeVisible (playlist);
    addAndMakeVisible (mixer);

    wirePanel (RackPanel,  &rack,  "Channel Rack", 0);
    wirePanel (PianoPanel, &piano, "Piano Roll",   1);
    wirePanel (MixerPanel, &mixer, "Mixer",        3);

    state.addChangeListener (this);
    engine.setMasterGain (state.masterVolume);
    engine.setTempo ((double) state.bpm);
    pushSequenceToEngine();

    if (juce::SystemStats::getEnvironmentVariable ("DAWN_NO_AUDIO", {}).isEmpty())
    {
        setAudioChannels (0, 2);

        auto setup = deviceManager.getAudioDeviceSetup();
        if (setup.bufferSize > 256)
        {
            setup.bufferSize = 256;
            deviceManager.setAudioDeviceSetup (setup, true);
        }
    }

    setWantsKeyboardFocus (true);
}

MainComponent::~MainComponent()
{
    state.removeChangeListener (this);
    shutdownAudio();
}

void MainComponent::wirePanel (int index, juce::Component* panel,
                               const juce::String& name, int visibilityIndex)
{
    slots[index].panel = panel;
    slots[index].name = name;

    if (auto* dp = dynamic_cast<DawnPanel*> (panel))
    {
        dp->onFloat = [this, index] { togglePopout (index); };
        dp->onClose = [this, index, visibilityIndex]
        {
            if (isPoppedOut (index))
                closePopout (index);
            state.showPanel[(size_t) visibilityIndex] = false;
            state.notify();
        };
    }
}

void MainComponent::prepareToPlay (int samplesPerBlockExpected, double sampleRate)
{
    engine.prepare (sampleRate, samplesPerBlockExpected);
    tempBuffer.setSize (2, samplesPerBlockExpected);
}

void MainComponent::getNextAudioBlock (const juce::AudioSourceChannelInfo& bufferToFill)
{
    bufferToFill.clearActiveBufferRegion();

    const int numSamples = bufferToFill.numSamples;
    const int numChannels = bufferToFill.buffer->getNumChannels();

    if (tempBuffer.getNumSamples() < numSamples)
        tempBuffer.setSize (2, numSamples);

    juce::AudioBuffer<float> sub (tempBuffer.getArrayOfWritePointers(), 2, 0, numSamples);
    juce::MidiBuffer midi;

    engine.process (sub, midi);

    for (int ch = 0; ch < numChannels; ++ch)
        bufferToFill.buffer->copyFrom (ch, bufferToFill.startSample, sub,
                                       juce::jmin (ch, sub.getNumChannels() - 1), 0, numSamples);
}

void MainComponent::releaseResources()
{
    engine.release();
}

void MainComponent::changeListenerCallback (juce::ChangeBroadcaster*)
{
    engine.setMasterGain (state.masterVolume);
    engine.setTempo ((double) state.bpm);
    engine.setPlaying (state.playing);
    pushSequenceToEngine();

    statusBar.tempo = juce::String ((double) state.bpm, 2) + " BPM";
    resized();
    repaint();
}

void MainComponent::pushSequenceToEngine()
{
    auto seq = std::make_shared<PatternSequence>();
    seq->totalSteps = StudioState::patternSteps;

    const bool anySolo = std::any_of (state.channels.begin(), state.channels.end(),
                                      [] (const RackChannel& c) { return c.solo; });

    for (const auto& ch : state.channels)
    {
        if (ch.muted || (anySolo && ! ch.solo))
            continue;

        const float vel = 0.85f * juce::jlimit (0.0f, 1.0f, (float) ch.volume / 100.0f);
        for (const auto& n : ch.notes)
            seq->notes.push_back (SequenceNote { n.note, n.start, n.length, vel });
    }

    engine.setSequence (seq);
}

void MainComponent::paint (juce::Graphics& g)
{
    g.fillAll (DawnTheme::bg);
}

void MainComponent::resized()
{
    auto area = getLocalBounds();

    titleBar.setBounds (area.removeFromTop (40));
    toolbar.setBounds (area.removeFromTop (72));
    statusBar.setBounds (area.removeFromBottom (24));

    auto content = area.reduced (6);

    const bool rackHere  = state.showPanel[0] && ! isPoppedOut (RackPanel);
    const bool pianoHere = state.showPanel[1] && ! isPoppedOut (PianoPanel);
    const bool mixHere   = state.showPanel[3] && ! isPoppedOut (MixerPanel);
    const bool listHere  = state.showPanel[2];

    rack.setVisible (rackHere);
    piano.setVisible (pianoHere);
    mixer.setVisible (mixHere);
    playlist.setVisible (listHere);
    browser.setVisible (true);

    // browser (always on the left)
    browser.setBounds (content.removeFromLeft (212));
    content.removeFromLeft (6);

    // mixer (right column)
    if (mixHere)
    {
        mixer.setBounds (content.removeFromRight (280));
        content.removeFromRight (6);
    }

    // top row: rack + piano
    const bool haveTop = rackHere || pianoHere;
    if (haveTop)
    {
        const int topH = juce::jlimit (180, juce::jmax (180, content.getHeight() - 120),
                                       juce::roundToInt (content.getHeight() * 0.46f));
        auto top = content.removeFromTop (topH);
        content.removeFromTop (6);

        if (rackHere)
        {
            const int rackW = juce::jlimit (280, 420,
                                            juce::roundToInt (top.getWidth() * 0.44f));
            rack.setBounds (top.removeFromLeft (rackW));
            if (pianoHere) top.removeFromLeft (6);
        }

        if (pianoHere)
            piano.setBounds (top);
    }

    // playlist fills whatever is left of the centre column
    if (listHere)
        playlist.setBounds (content);
}

bool MainComponent::isPoppedOut (int index) const noexcept
{
    return slots[index].window != nullptr;
}

void MainComponent::togglePopout (int index)
{
    if (slots[index].panel == nullptr)
        return;

    if (slots[index].window != nullptr)
    {
        slots[index].window->toFront (true);
        return;
    }

    openPopout (index);
}

void MainComponent::openPopout (int index)
{
    if (slots[index].panel == nullptr || slots[index].window != nullptr)
        return;

    auto* panel = slots[index].panel;

    slots[index].window = std::make_unique<FloatingPanelWindow> (
        slots[index].name, *panel, [this, index] { closePopout (index); });

    resized();
    repaint();
}

void MainComponent::closePopout (int index)
{
    if (slots[index].window == nullptr)
        return;

    slots[index].window->clearContentComponent();
    slots[index].window.reset();

    if (slots[index].panel != nullptr)
        addAndMakeVisible (*slots[index].panel);

    resized();
    repaint();
}
