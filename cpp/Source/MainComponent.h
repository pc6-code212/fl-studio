#pragma once

#include <JuceHeader.h>
#include "AudioEngine.h"
#include "StudioState.h"
#include "Theme.h"
#include "TitleBar.h"
#include "Toolbar.h"
#include "StatusBar.h"
#include "BrowserPanel.h"
#include "ChannelRack.h"
#include "PianoRoll.h"
#include "PlaylistPanel.h"
#include "Mixer.h"

class FloatingPanelWindow;

/** Root UI assembled to match the native studio layout. Owns the audio engine. */
class MainComponent : public juce::AudioAppComponent,
                      private juce::ChangeListener
{
public:
    MainComponent();
    ~MainComponent() override;

    void prepareToPlay (int samplesPerBlockExpected, double sampleRate) override;
    void getNextAudioBlock (const juce::AudioSourceChannelInfo& bufferToFill) override;
    void releaseResources() override;

    void paint (juce::Graphics& g) override;
    void resized() override;

private:
    enum PanelId { RackPanel = 0, PianoPanel, MixerPanel, NumPanels };

    struct PanelSlot
    {
        juce::Component* panel = nullptr;
        juce::String name;
        std::unique_ptr<FloatingPanelWindow> window;
    };

    void changeListenerCallback (juce::ChangeBroadcaster*) override;
    void pushSequenceToEngine();
    void togglePopout (int index);
    void openPopout (int index);
    void closePopout (int index);
    bool isPoppedOut (int index) const noexcept;
    void wirePanel (int index, juce::Component* panel, const juce::String& name, int visibilityIndex);

    AudioEngine engine;
    StudioState state;

    TitleBar titleBar;
    StudioToolbar toolbar { state };
    StatusBar statusBar;
    BrowserPanel browser { engine };
    ChannelRack rack { state, engine };
    PianoRoll piano { state, engine };
    PlaylistPanel playlist { state };
    Mixer mixer { state };

    PanelSlot slots[NumPanels];

    juce::AudioBuffer<float> tempBuffer;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR (MainComponent)
};
