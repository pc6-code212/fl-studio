#include <JuceHeader.h>
#include "MainComponent.h"

class DawnApplication : public juce::JUCEApplication
{
public:
    const juce::String getApplicationName() override    { return "Dawn DAW"; }
    const juce::String getApplicationVersion() override { return "0.1.0"; }
    bool moreThanOneInstanceAllowed() override          { return true; }

    void initialise(const juce::String&) override
    {
        lookAndFeel = std::make_unique<juce::LookAndFeel_V4>(
            juce::LookAndFeel_V4::getDarkColourScheme());
        juce::LookAndFeel::setDefaultLookAndFeel(lookAndFeel.get());

        mainWindow = std::make_unique<MainWindow>(getApplicationName());
    }

    void shutdown() override
    {
        mainWindow = nullptr;
        lookAndFeel = nullptr;
    }

    void systemRequestedQuit() override { quit(); }

    class MainWindow : public juce::DocumentWindow
    {
    public:
        explicit MainWindow(juce::String name)
            : DocumentWindow(name, juce::Colour(0xff0b0c0e),
                             DocumentWindow::allButtons)
        {
            setUsingNativeTitleBar(true);
            setContentOwned(new MainComponent(), false);
            setResizable(true, true);
            setResizeLimits(820, 520, 100000, 100000);

            // Start big but never larger than the screen, so the window edges
            // (and thus resizing) are always reachable on smaller displays.
            const auto screen = juce::Desktop::getInstance()
                .getDisplays().getPrimaryDisplay()->userBounds;
            const int maxW = juce::jmax(820, juce::roundToInt(screen.getWidth()) - 80);
            const int maxH = juce::jmax(520, juce::roundToInt(screen.getHeight()) - 80);
            const int w = juce::jlimit(820, maxW, 1400);
            const int h = juce::jlimit(520, maxH, 860);
            centreWithSize(w, h);
            setVisible(true);
        }

        void closeButtonPressed() override
        {
            juce::JUCEApplication::getInstance()->systemRequestedQuit();
        }

    private:
        JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR(MainWindow)
    };

private:
    std::unique_ptr<juce::LookAndFeel_V4> lookAndFeel;
    std::unique_ptr<MainWindow> mainWindow;
};

START_JUCE_APPLICATION(DawnApplication)
