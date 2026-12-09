#pragma once

#include <JuceHeader.h>
#include "Theme.h"
#include <functional>

/** A small rotary control used in the toolbar and mixer strips. */
class Knob : public juce::Component
{
public:
    Knob() = default;

    void setValue (float v, juce::NotificationType n = juce::sendNotification)
    {
        v = juce::jlimit (0.0f, 1.0f, v);
        if (std::abs (v - value) < 1e-4f) return;
        value = v;
        repaint();
        if (n != juce::dontSendNotification && onValueChange) onValueChange (value);
    }
    float getValue() const noexcept { return value; }

    std::function<void (float)> onValueChange;

    void paint (juce::Graphics& g) override
    {
        auto c = getLocalBounds().toFloat();
        const float r = juce::jmin (c.getWidth(), c.getHeight()) * 0.5f - 2.0f;
        auto centre = c.getCentre();
        juce::Rectangle<float> circle (centre.x - r, centre.y - r, 2 * r, 2 * r);

        g.setColour (juce::Colour (0xff0e0f11));
        g.fillEllipse (circle);
        g.setColour (DawnTheme::line);
        g.drawEllipse (circle, 1.0f);

        const float start = juce::MathConstants<float>::pi * 1.25f;
        const float end   = juce::MathConstants<float>::pi * 2.75f;
        const float ang   = start + value * (end - start);

        juce::Path arc;
        arc.addCentredArc (centre.x, centre.y, r - 2.5f, r - 2.5f, 0.0f, start, ang, true);
        g.setColour (DawnTheme::accent);
        g.strokePath (arc, juce::PathStrokeType (2.2f));

        const juce::Point<float> tip (centre.x + std::cos (ang) * (r - 4.0f),
                                      centre.y + std::sin (ang) * (r - 4.0f));
        g.drawLine (centre.x, centre.y, tip.x, tip.y, 1.6f);
        g.fillEllipse (centre.x - 1.5f, centre.y - 1.5f, 3.0f, 3.0f);
    }

    void mouseDown (const juce::MouseEvent& e) override { dragStart = value; lastY = e.getPosition().y; }
    void mouseDrag (const juce::MouseEvent& e) override
    {
        const float delta = (float) (lastY - e.getPosition().y) / 120.0f;
        setValue (dragStart + delta);
    }
    void mouseDoubleClick (const juce::MouseEvent&) override { setValue (0.5f); }

private:
    float value = 0.5f, dragStart = 0.5f;
    int lastY = 0;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR(Knob)
};

/** Segmented level meter, optional vertical orientation. */
class MeterBar : public juce::Component
{
public:
    explicit MeterBar (bool vertical = false) : isVertical (vertical) {}
    void setLevel (float l) { level = juce::jlimit (0.0f, 1.0f, l); repaint(); }

    void paint (juce::Graphics& g) override
    {
        auto b = getLocalBounds().toFloat();
        g.setColour (juce::Colour (0xff0c0d0f));
        g.fillRoundedRectangle (b, 2.0f);

        const int segs = isVertical ? juce::jmax (1, getHeight() / 5) : juce::jmax (1, getWidth() / 5);
        const int lit  = juce::roundToInt (segs * level);

        for (int i = 0; i < segs; ++i)
        {
            const float t = (float) i / (float) juce::jmax (1, segs - 1);
            juce::Colour col = t > 0.86f ? DawnTheme::red
                             : t > 0.66f ? DawnTheme::yellow
                                         : DawnTheme::green;
            if (i >= lit) col = col.withMultipliedAlpha (0.12f);

            if (isVertical)
            {
                const float segH = b.getHeight() / (float) segs;
                juce::Rectangle<float> seg (b.getX() + 1.0f,
                                            b.getBottom() - (i + 1) * segH + 1.0f,
                                            b.getWidth() - 2.0f, segH - 1.5f);
                g.setColour (col);
                g.fillRect (seg);
            }
            else
            {
                const float segW = b.getWidth() / (float) segs;
                juce::Rectangle<float> seg (b.getX() + i * segW + 1.0f, b.getY() + 1.0f,
                                            segW - 1.5f, b.getHeight() - 2.0f);
                g.setColour (col);
                g.fillRect (seg);
            }
        }

        g.setColour (DawnTheme::border);
        g.drawRoundedRectangle (b.reduced (0.5f), 2.0f, 1.0f);
    }

private:
    bool isVertical;
    float level = 0.6f;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR(MeterBar)
};

/**
    Base class for a FL-style panel: a gradient header with title/hint and the
    usual float / collapse / maximise / close mini-buttons, plus a painted body.
*/
class DawnPanel : public juce::Component
{
public:
    DawnPanel (juce::String panelTitle, juce::String panelHint = {})
        : titleText (std::move (panelTitle)), hintText (std::move (panelHint))
    {
        auto setup = [this] (juce::TextButton& b, const juce::String& t, const juce::String& tip)
        {
            b.setButtonText (t);
            b.setTooltip (tip);
            b.setColour (juce::TextButton::buttonColourId, juce::Colour (0xff2f3338));
            b.setColour (juce::TextButton::textColourOffId, DawnTheme::textDim);
            addAndMakeVisible (b);
        };

        setup (floatBtn, juce::String::fromUTF8 ("\u2197"), "Float panel");
        setup (collapseBtn, juce::String::fromUTF8 ("\u2013"), "Collapse");
        setup (maxBtn, juce::String::fromUTF8 ("\u25A1"), "Maximise");
        setup (closeBtn, juce::String::fromUTF8 ("\u2715"), "Close");

        floatBtn.onClick    = [this] { if (onFloat)    onFloat(); };
        collapseBtn.onClick = [this] { setCollapsed (! collapsed); };
        maxBtn.onClick      = [this] { if (onMaximize) onMaximize(); };
        closeBtn.onClick    = [this] { if (onClose)    onClose(); };
    }

    void setTitle (const juce::String& t) { titleText = t; repaint(); }
    void setHint  (const juce::String& h) { hintText = h; repaint(); }

    bool isCollapsed() const noexcept { return collapsed; }
    void setCollapsed (bool c)
    {
        collapsed = c;
        collapseBtn.setButtonText (juce::String::fromUTF8 (c ? "\u25BE" : "\u2013"));
        resized();
        repaint();
    }

    void showHeaderButtons (bool canFloat, bool canMax)
    {
        floatBtn.setVisible (canFloat);
        maxBtn.setVisible (canMax);
    }
    void showCloseButton (bool s) { closeBtn.setVisible (s); }

    std::function<void()> onFloat, onClose, onMaximize;

    void paint (juce::Graphics& g) override
    {
        headerArea = getLocalBounds().withHeight (headerHeight);
        bodyArea = collapsed ? juce::Rectangle<int>()
                             : getLocalBounds().withTrimmedTop (headerHeight).reduced (6);

        DawnTheme::paintPanel (g, getLocalBounds(), headerArea.withWidth (getWidth()));

        // header text
        auto textArea = headerArea.reduced (10, 0).withTrimmedRight (buttonZone());
        g.setColour (DawnTheme::text);
        g.setFont (DawnTheme::font (12.5f, true));
        g.drawText (titleText, textArea, juce::Justification::centredLeft, true);

        const int tw = juce::jmin (textArea.getWidth(),
                                   26 + 7 * (int) titleText.length());

        if (hintText.isNotEmpty())
        {
            g.setColour (DawnTheme::textDim);
            g.setFont (DawnTheme::font (10.5f, false));
            auto hintArea = textArea.withTrimmedLeft (tw + 14);
            g.drawText (hintText, hintArea, juce::Justification::centredLeft, true);
        }

        // amber underline
        g.setColour (DawnTheme::accent);
        g.fillRect (textArea.getX(), headerArea.getBottom() - 2, tw, 2);

        if (! collapsed)
        {
            g.saveState();
            g.reduceClipRegion (bodyArea);
            paintBody (g, bodyArea);
            g.restoreState();
        }
    }

    void resized() override
    {
        headerArea = getLocalBounds().withHeight (headerHeight);

        juce::Rectangle<int> buttons = headerArea.reduced (4, 4).removeFromRight (buttonZone());
        const int bw = 22;
        auto place = [&] (juce::Component& c)
        {
            if (c.isVisible()) c.setBounds (buttons.removeFromRight (bw));
        };
        place (closeBtn);
        place (maxBtn);
        place (collapseBtn);
        place (floatBtn);

        bodyArea = collapsed ? juce::Rectangle<int>()
                             : getLocalBounds().withTrimmedTop (headerHeight).reduced (6);
        resizedBody (bodyArea);
    }

protected:
    virtual void paintBody (juce::Graphics&, juce::Rectangle<int>) {}
    virtual void resizedBody (juce::Rectangle<int>) {}

    juce::Rectangle<int> bodyArea;
    juce::Rectangle<int> headerArea;

private:
    int buttonZone() const noexcept
    {
        int n = 0;
        if (floatBtn.isVisible()) ++n;
        if (maxBtn.isVisible()) ++n;
        n += 2; // collapse + close
        return n * 22 + 8;
    }

    juce::String titleText, hintText;
    bool collapsed = false;
    static constexpr int headerHeight = 30;

    juce::TextButton floatBtn, collapseBtn, maxBtn, closeBtn;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR (DawnPanel)
};
