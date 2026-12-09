#pragma once

#include <JuceHeader.h>
#include "Theme.h"
#include <functional>

/** A free-floating window that hosts one of the main panels (non-owned). */
class FloatingPanelWindow : public juce::DocumentWindow
{
public:
    FloatingPanelWindow (const juce::String& name, juce::Component& content,
                         std::function<void()> onClosed)
        : juce::DocumentWindow (name, DawnTheme::panel, juce::DocumentWindow::closeButton),
          closeCallback (std::move (onClosed))
    {
        setUsingNativeTitleBar (true);
        setContentNonOwned (&content, false);
        setResizable (true, false);
        setResizeLimits (320, 200, 100000, 100000);
        setSize (620, 520);
        setVisible (true);
    }

    void closeButtonPressed() override
    {
        auto cb = closeCallback;
        juce::MessageManager::callAsync ([cb] { if (cb) cb(); });
    }

private:
    std::function<void()> closeCallback;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR (FloatingPanelWindow)
};
