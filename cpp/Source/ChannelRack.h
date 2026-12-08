#pragma once

#include <JuceHeader.h>

class AudioEngine;

/** Left-hand channel rack: lists instruments and loads VST3 plugins. */
class ChannelRack : public juce::Component
{
public:
    explicit ChannelRack(AudioEngine& engineToUse);
    ~ChannelRack() override;

    void paint(juce::Graphics& g) override;
    void resized() override;

    const juce::StringArray& getChannels() const noexcept { return channels; }

    /** Rebuild the list from the engine's current state. */
    void refreshFromEngine();

private:
    void choosePlugin();

    AudioEngine& engine;
    juce::Label title;
    juce::ListBox list;
    juce::TextButton addSynth { "+ Synth" };
    juce::TextButton loadVst { "Load VST3..." };
    juce::StringArray channels { "Built-in Synth" };
    std::unique_ptr<juce::ListBoxModel> model;
    std::unique_ptr<juce::FileChooser> chooser;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR(ChannelRack)
};
