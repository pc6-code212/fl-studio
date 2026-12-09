#pragma once

#include <JuceHeader.h>

/** Palette + look-and-feel mirroring the native (Qt) Dawn/FL theme. */
namespace DawnTheme
{
    inline const juce::Colour bg        { 0xff16171a };
    inline const juce::Colour panel     { 0xff232529 };
    inline const juce::Colour panelLow  { 0xff1f2125 };
    inline const juce::Colour panel2    { 0xff2b2e33 };
    inline const juce::Colour panel3    { 0xff34383e };
    inline const juce::Colour border    { 0xff111214 };
    inline const juce::Colour line      { 0xff3c4047 };
    inline const juce::Colour text      { 0xffc9ccd1 };
    inline const juce::Colour textDim   { 0xff83878e };
    inline const juce::Colour accent    { 0xfff5a623 };
    inline const juce::Colour accent2   { 0xffff7b00 };
    inline const juce::Colour green     { 0xff63c74d };
    inline const juce::Colour red       { 0xffe2574c };
    inline const juce::Colour yellow    { 0xffd8c049 };
    inline const juce::Colour headerTop { 0xff33373c };
    inline const juce::Colour headerBot { 0xff282b2f };
    inline const juce::Colour keyWhite  { 0xffe6e6e6 };
    inline const juce::Colour keyBlack  { 0xff171717 };

    inline juce::Font font (float h, bool bold = false)
    {
        return juce::Font (juce::FontOptions (h, bold ? juce::Font::bold : juce::Font::plain));
    }

    /** Rounded panel body with a header strip and amber title underline. */
    inline void paintPanel (juce::Graphics& g, juce::Rectangle<int> b, juce::Rectangle<int> header)
    {
        auto r = b.toFloat();
        juce::ColourGradient body (panel, r.getX(), r.getY(), panelLow, r.getX(), r.getBottom(), false);
        g.setGradientFill (body);
        g.fillRoundedRectangle (r, 6.0f);

        if (! header.isEmpty())
        {
            auto h = header.toFloat();
            juce::ColourGradient hg (headerTop, h.getX(), h.getY(), headerBot, h.getX(), h.getBottom(), false);
            g.setGradientFill (hg);
            g.fillRoundedRectangle (h, 5.0f);
            g.setColour (border);
            g.drawHorizontalLine (header.getBottom() - 1, (float) header.getX(), (float) header.getRight());
        }

        g.setColour (border);
        g.drawRoundedRectangle (r.reduced (0.5f), 6.0f, 1.0f);
    }
}

/** Dark look-and-feel with amber controls, echoing the native app. */
class DawnLookAndFeel : public juce::LookAndFeel_V4
{
public:
    DawnLookAndFeel()
    {
        setColour (juce::ResizableWindow::backgroundColourId, DawnTheme::bg);
        setColour (juce::TextButton::buttonColourId,  DawnTheme::panel3);
        setColour (juce::TextButton::buttonOnColourId, DawnTheme::accent);
        setColour (juce::TextButton::textColourOffId,   DawnTheme::text);
        setColour (juce::TextButton::textColourOnId,    juce::Colours::black);
        setColour (juce::Label::textColourId,           DawnTheme::text);
        setColour (juce::TextEditor::backgroundColourId, juce::Colour (0xff101114));
        setColour (juce::TextEditor::textColourId,      DawnTheme::accent);
        setColour (juce::TextEditor::outlineColourId,   juce::Colour (0xff0a0b0c));
        setColour (juce::ComboBox::backgroundColourId,  juce::Colour (0xff101114));
        setColour (juce::ComboBox::textColourId,        DawnTheme::text);
        setColour (juce::ComboBox::outlineColourId,     juce::Colour (0xff0e0f11));
        setColour (juce::ComboBox::arrowColourId,       DawnTheme::textDim);
        setColour (juce::PopupMenu::backgroundColourId, DawnTheme::panel2);
        setColour (juce::PopupMenu::textColourId,       DawnTheme::text);
        setColour (juce::PopupMenu::highlightedBackgroundColourId, DawnTheme::accent);
        setColour (juce::PopupMenu::highlightedTextColourId, juce::Colours::black);
        setColour (juce::Slider::thumbColourId,         DawnTheme::accent);
        setColour (juce::Slider::trackColourId,         DawnTheme::accent.withAlpha (0.6f));
        setColour (juce::Slider::backgroundColourId,    juce::Colour (0xff101114));
        setColour (juce::ScrollBar::thumbColourId,      juce::Colour (0xff5c626b));
        setColour (juce::ScrollBar::trackColourId,      juce::Colour (0xff141518));
    }

    void drawButtonBackground (juce::Graphics& g, juce::Button& button,
                               const juce::Colour& backgroundColour,
                               bool isHighlighted, bool isDown) override
    {
        auto b = button.getLocalBounds().toFloat().reduced (0.5f);
        juce::Colour base = backgroundColour;
        if (isDown)             base = DawnTheme::accent;
        else if (isHighlighted) base = base.brighter (0.2f);

        juce::ColourGradient grad (base.brighter (0.10f), b.getX(), b.getY(),
                                   base.darker (0.18f), b.getX(), b.getBottom(), false);
        g.setGradientFill (grad);
        g.fillRoundedRectangle (b, 4.0f);
        g.setColour (juce::Colour (0xff0f1012));
        g.drawRoundedRectangle (b, 4.0f, 1.0f);
    }

    void drawButtonText (juce::Graphics& g, juce::TextButton& button,
                         bool /*isHighlighted*/, bool /*isDown*/) override
    {
        g.setFont (DawnTheme::font (12.0f, true));
        g.setColour (button.findColour (button.getToggleState() ? juce::TextButton::textColourOnId
                                                                : juce::TextButton::textColourOffId));
        g.drawFittedText (button.getButtonText(), button.getLocalBounds().reduced (3, 0),
                          juce::Justification::centred, 1);
    }

    void drawLinearSlider (juce::Graphics& g, int x, int y, int width, int height,
                           float sliderPos, float /*minP*/, float /*maxP*/,
                           const juce::Slider::SliderStyle style, juce::Slider& slider) override
    {
        if (style == juce::Slider::LinearVertical)
        {
            const float cx = (float) (x + width / 2);
            juce::Rectangle<float> track (cx - 2.0f, (float) y, 4.0f, (float) height);
            g.setColour (juce::Colour (0xff101114));
            g.fillRoundedRectangle (track, 2.0f);
            g.setColour (DawnTheme::border);
            g.drawRoundedRectangle (track, 2.0f, 1.0f);

            juce::Rectangle<float> cap (cx - 9.0f, sliderPos - 5.0f, 18.0f, 10.0f);
            juce::ColourGradient cg (DawnTheme::panel3.brighter (0.25f), cap.getX(), cap.getY(),
                                     DawnTheme::panel3.darker (0.2f), cap.getX(), cap.getBottom(), false);
            g.setGradientFill (cg);
            g.fillRoundedRectangle (cap, 2.0f);
            g.setColour (DawnTheme::accent);
            g.drawRoundedRectangle (cap, 2.0f, 1.0f);
            return;
        }

        juce::LookAndFeel_V4::drawLinearSlider (g, x, y, width, height, sliderPos,
                                                0.0f, 0.0f, style, slider);
    }

    void drawComboBox (juce::Graphics& g, int width, int height, bool,
                       int, int, int, int, juce::ComboBox& box) override
    {
        juce::Rectangle<float> b (0.0f, 0.0f, (float) width, (float) height);
        g.setColour (juce::Colour (0xff101114));
        g.fillRoundedRectangle (b.reduced (0.5f), 3.0f);
        g.setColour (juce::Colour (0xff0e0f11));
        g.drawRoundedRectangle (b.reduced (0.5f), 3.0f, 1.0f);

        juce::Path arrow;
        const float ax = (float) width - 12.0f, ay = (float) height * 0.5f;
        arrow.startNewSubPath (ax - 3.0f, ay - 1.5f);
        arrow.lineTo (ax, ay + 2.0f);
        arrow.lineTo (ax + 3.0f, ay - 1.5f);
        g.setColour (box.findColour (juce::ComboBox::arrowColourId));
        g.strokePath (arrow, juce::PathStrokeType (1.4f));
    }
};
