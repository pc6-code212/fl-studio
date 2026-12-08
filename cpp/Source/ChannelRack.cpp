#include "ChannelRack.h"
#include "AudioEngine.h"

namespace
{
    class ChannelListModel : public juce::ListBoxModel
    {
    public:
        explicit ChannelListModel(ChannelRack& ownerToUse) : owner(ownerToUse) {}

        int getNumRows() override { return owner.getChannels().size(); }

        void paintListBoxItem(int rowNumber, juce::Graphics& g,
                              int width, int height, bool rowIsSelected) override
        {
            const auto& items = owner.getChannels();
            if (! juce::isPositiveAndBelow(rowNumber, items.size()))
                return;

            g.fillAll(rowIsSelected ? juce::Colour(0xff3a7bd5)
                                    : juce::Colour(0xff202226));
            g.setColour(juce::Colours::white);
            g.setFont(14.0f);
            g.drawText(items[rowNumber], 12, 0, width - 12, height,
                       juce::Justification::centredLeft);
        }

    private:
        ChannelRack& owner;
    };
}

ChannelRack::ChannelRack(AudioEngine& engineToUse) : engine(engineToUse)
{
    title.setText("Channel Rack", juce::dontSendNotification);
    title.setFont(juce::FontOptions(16.0f, juce::Font::bold));
    title.setColour(juce::Label::textColourId, juce::Colours::white);
    addAndMakeVisible(title);

    model = std::make_unique<ChannelListModel>(*this);
    list.setModel(model.get());
    list.setRowHeight(30);
    list.setColour(juce::ListBox::backgroundColourId, juce::Colour(0xff16181c));
    list.setColour(juce::ListBox::outlineColourId, juce::Colour(0xff33373d));
    addAndMakeVisible(list);

    addSynth.onClick = [this]
    {
        engine.unloadPlugin();
        refreshFromEngine();
    };
    addAndMakeVisible(addSynth);

    loadVst.onClick = [this] { choosePlugin(); };
    addAndMakeVisible(loadVst);
}

ChannelRack::~ChannelRack() = default;

void ChannelRack::paint(juce::Graphics& g)
{
    g.fillAll(juce::Colour(0xff111316));
}

void ChannelRack::resized()
{
    auto area = getLocalBounds().reduced(8);
    title.setBounds(area.removeFromTop(28));
    area.removeFromTop(6);

    auto buttons = area.removeFromBottom(34);
    addSynth.setBounds(buttons.removeFromLeft(buttons.getWidth() / 2).reduced(2));
    loadVst.setBounds(buttons.reduced(2));

    list.setBounds(area);
}

void ChannelRack::refreshFromEngine()
{
    channels.clearQuick();
    const auto loaded = engine.getLoadedPluginName();
    channels.add(loaded.isNotEmpty() ? loaded : juce::String("Built-in Synth"));
    list.updateContent();
    list.selectRow(0, true, true);
    repaint();
}

void ChannelRack::choosePlugin()
{
    chooser = std::make_unique<juce::FileChooser>(
        "Load a VST3 plugin",
        juce::File::getSpecialLocation(juce::File::userDocumentsDirectory),
        "*.vst3");

    auto chooserFlags = juce::FileBrowserComponent::openMode
                      | juce::FileBrowserComponent::canSelectFiles;

    chooser->launchAsync(chooserFlags, [this](const juce::FileChooser& fc)
    {
        const auto file = fc.getResult();
        if (file == juce::File())
            return;

        juce::String errorMessage;
        if (engine.loadPlugin(file, errorMessage))
        {
            refreshFromEngine();
        }
        else
        {
            juce::NativeMessageBox::showMessageBoxAsync(
                juce::MessageBoxIconType::WarningIcon,
                "Plugin failed to load",
                errorMessage);
        }
    });
}
