#include "BrowserPanel.h"
#include "AudioEngine.h"
#include <algorithm>

namespace
{
    bool isPluginFile (const juce::File& f)
    {
        const auto ext = f.getFileExtension().toLowerCase();
        return ext == ".dll" || ext == ".vst" || ext == ".vst3";
    }

    bool isSampleFile (const juce::File& f)
    {
        const auto ext = f.getFileExtension().toLowerCase();
        return ext == ".wav"  || ext == ".aif" || ext == ".aiff" || ext == ".flac"
            || ext == ".mp3"  || ext == ".ogg" || ext == ".wma"  || ext == ".m4a";
    }

    juce::String cleanPluginName (const juce::File& f)
    {
        auto name = f.getFileNameWithoutExtension();
        const char* suffixes[] = { " win64", " win32", "_x64", "_x86", "-x64", "-x86" };

        for (auto* s : suffixes)
            if (name.endsWithIgnoreCase (s))
                name = name.dropLastCharacters ((int) juce::String (s).length());

        return name.trim();
    }

    juce::Array<juce::File> listChildren (const juce::File& dir, bool directories)
    {
        juce::Array<juce::File> result;
        dir.findChildFiles (result, directories ? juce::File::findDirectories
                                                : juce::File::findFiles, false, "*");

        std::sort (result.begin(), result.end(), [] (const juce::File& a, const juce::File& b)
        {
            return a.getFileName().compareIgnoreCase (b.getFileName()) < 0;
        });
        return result;
    }
}

BrowserPanel::BrowserPanel (AudioEngine& e)
    : DawnPanel ("Browser", "Samples & plugins"), engine (e)
{
    showHeaderButtons (false, false);
    showCloseButton (false);
    setCollapsed (false);

    viewport.setViewedComponent (&list, false);
    viewport.setScrollBarsShown (true, false);
    addAndMakeVisible (viewport);

    refreshButton.setColour (juce::TextButton::buttonColourId, DawnTheme::panel3);
    refreshButton.onClick = [this] { rebuild(); };
    addAndMakeVisible (refreshButton);

    statusLabel.setColour (juce::Label::textColourId, DawnTheme::textDim);
    statusLabel.setFont (DawnTheme::font (10.5f));
    statusLabel.setJustificationType (juce::Justification::centredLeft);
    statusLabel.setInterceptsMouseClicks (false, false);
    addAndMakeVisible (statusLabel);

    rebuild();
}

BrowserPanel::~BrowserPanel()
{
    viewport.setViewedComponent (nullptr, false);
}

juce::File BrowserPanel::locateSamplesRoot()
{
    juce::Array<juce::File> candidates;

    candidates.add (juce::File ("C:/Apps/protect/dev/fl studio/samples"));
    candidates.add (juce::File::getCurrentWorkingDirectory().getChildFile ("samples"));
    candidates.add (juce::File::getCurrentWorkingDirectory().getParentDirectory().getChildFile ("samples"));

    auto exeDir = juce::File::getSpecialLocation (juce::File::currentExecutableFile)
                      .getParentDirectory();
    for (int i = 0; i < 5; ++i)
    {
        candidates.add (exeDir.getChildFile ("samples"));
        exeDir = exeDir.getParentDirectory();
    }

    for (const auto& c : candidates)
        if (c.isDirectory())
            return c;

    return candidates[0];
}

void BrowserPanel::scanInto (Node& parent, const juce::File& dir, Node::Kind leafKind)
{
    if (! dir.isDirectory())
        return;

    for (const auto& child : listChildren (dir, true))
    {
        if (child.isHidden())
            continue;

        if (leafKind == Node::plugin && child.getFileName().endsWithIgnoreCase (".vst3"))
        {
            auto leaf = std::make_unique<Node>();
            leaf->name = child.getFileNameWithoutExtension();
            leaf->file = child;
            leaf->kind = Node::plugin;
            parent.children.push_back (std::move (leaf));
            continue;
        }

        auto folder = std::make_unique<Node>();
        folder->name = child.getFileName();
        folder->file = child;
        folder->kind = Node::folder;
        scanInto (*folder, child, leafKind);

        if (! folder->children.empty())
            parent.children.push_back (std::move (folder));
    }

    for (const auto& child : listChildren (dir, false))
    {
        if (child.isHidden())
            continue;

        const bool wanted = leafKind == Node::plugin ? isPluginFile (child)
                                                     : isSampleFile (child);
        if (! wanted)
            continue;

        auto leaf = std::make_unique<Node>();
        leaf->name = leafKind == Node::plugin ? cleanPluginName (child)
                                              : child.getFileNameWithoutExtension();
        leaf->file = child;
        leaf->kind = leafKind;
        parent.children.push_back (std::move (leaf));
    }
}

void BrowserPanel::rebuild()
{
    root.children.clear();

    const auto rootDir = locateSamplesRoot();

    auto plugins = std::make_unique<Node>();
    plugins->name = "Plugins";
    plugins->file = rootDir.getChildFile ("plugins");
    plugins->kind = Node::root;
    scanInto (*plugins, plugins->file, Node::plugin);

    auto samples = std::make_unique<Node>();
    samples->name = "Samples";
    samples->file = rootDir.getChildFile ("samples");
    samples->kind = Node::root;
    scanInto (*samples, samples->file, Node::sample);

    root.children.push_back (std::move (plugins));
    root.children.push_back (std::move (samples));

    selectedRow = -1;
    rows.clear();
    for (auto& c : root.children)
        flatten (*c, 0);

    statusLabel.setText (juce::String ((int) rows.size()) + " items  -  " + rootDir.getFullPathName(),
                         juce::dontSendNotification);
    updateListSize();
    list.repaint();
}

void BrowserPanel::flatten (Node& node, int depth)
{
    rows.push_back ({ &node, depth });

    if (node.expanded)
        for (auto& c : node.children)
            flatten (*c, depth + 1);
}

void BrowserPanel::updateListSize()
{
    const int height = juce::jmax ((int) rows.size() * rowHeight, viewport.getHeight());
    const int width  = juce::jmax (1, viewport.getMaximumVisibleWidth());
    list.setSize (width, height);
}

void BrowserPanel::paintBody (juce::Graphics& g, juce::Rectangle<int> area)
{
    g.setColour (DawnTheme::panelLow);
    g.fillRect (area);
}

void BrowserPanel::resizedBody (juce::Rectangle<int> area)
{
    auto top = area.removeFromTop (26);
    refreshButton.setBounds (top.removeFromRight (68).reduced (1, 1));

    auto bottom = area.removeFromBottom (20);
    statusLabel.setBounds (bottom);

    viewport.setBounds (area);
    updateListSize();
}

int BrowserPanel::rowAt (int y) const
{
    const int row = y / rowHeight;
    return juce::isPositiveAndBelow (row, (int) rows.size()) ? row : -1;
}

void BrowserPanel::toggleRow (int row)
{
    if (! juce::isPositiveAndBelow (row, (int) rows.size()))
        return;

    auto* node = rows[(size_t) row].node;
    if (node == nullptr)
        return;

    node->expanded = ! node->expanded;

    rows.clear();
    for (auto& c : root.children)
        flatten (*c, 0);

    updateListSize();
    list.repaint();
    viewport.repaint();
}

void BrowserPanel::activateRow (int row)
{
    if (! juce::isPositiveAndBelow (row, (int) rows.size()))
        return;

    auto* node = rows[(size_t) row].node;
    if (node == nullptr)
        return;

    if (node->kind == Node::plugin)
    {
        juce::String error;
        if (engine.loadPlugin (node->file, error))
            statusLabel.setText ("Loaded plugin: " + engine.getLoadedPluginName(),
                                 juce::dontSendNotification);
        else
            statusLabel.setText (error, juce::dontSendNotification);
    }
    else if (node->kind == Node::sample)
    {
        juce::String error;
        if (engine.loadSample (node->file, error))
        {
            engine.previewSample();
            statusLabel.setText ("Preview: " + node->name, juce::dontSendNotification);
        }
        else
        {
            statusLabel.setText (error, juce::dontSendNotification);
        }
    }
}

void BrowserPanel::ListComp::paint (juce::Graphics& g)
{
    g.fillAll (DawnTheme::panelLow);

    for (int i = 0; i < (int) owner.rows.size(); ++i)
    {
        const auto& row = owner.rows[(size_t) i];
        auto* node = row.node;
        if (node == nullptr)
            continue;

        const int rh = BrowserPanel::rowHeight;
        auto line = juce::Rectangle<int> (0, i * rh, getWidth(), rh);

        if (i == owner.selectedRow)
        {
            g.setColour (DawnTheme::accent.withAlpha (0.18f));
            g.fillRect (line);
            g.setColour (DawnTheme::accent);
            g.fillRect (line.getX(), line.getY(), 2, line.getHeight());
        }
        else if (i % 2 == 1)
        {
            g.setColour (juce::Colours::white.withAlpha (0.015f));
            g.fillRect (line);
        }

        const int x = 6 + row.depth * 14;
        const bool hasChildren = ! node->children.empty();

        if (hasChildren)
        {
            g.setColour (DawnTheme::accent.withAlpha (0.9f));
            g.setFont (DawnTheme::font (10.0f, true));
            g.drawText (juce::String::fromUTF8 (node->expanded ? "\u25BE" : "\u25B8"),
                        x, line.getY(), 12, line.getHeight(), juce::Justification::centredLeft);
        }

        const int textX = x + 15;
        const int textW = line.getWidth() - textX - 6;

        if (node->kind == Node::plugin)
        {
            g.setColour (DawnTheme::green);
            g.fillEllipse ((float) (textX - 9), (float) line.getCentreY() - 2.0f, 4.0f, 4.0f);
            g.setColour (DawnTheme::text);
            g.setFont (DawnTheme::font (11.5f));
        }
        else if (node->kind == Node::sample)
        {
            g.setColour (DawnTheme::accent2);
            g.fillEllipse ((float) (textX - 9), (float) line.getCentreY() - 2.0f, 4.0f, 4.0f);
            g.setColour (DawnTheme::textDim);
            g.setFont (DawnTheme::font (11.5f));
        }
        else
        {
            g.setColour (node->kind == Node::root ? DawnTheme::text : DawnTheme::text.withAlpha (0.9f));
            g.setFont (DawnTheme::font (11.5f, node->kind == Node::root));
        }

        g.drawText (node->name, textX, line.getY(), textW, line.getHeight(),
                    juce::Justification::centredLeft, true);
    }
}

void BrowserPanel::ListComp::mouseDown (const juce::MouseEvent& e)
{
    const int row = owner.rowAt (e.getPosition().y);
    if (row < 0)
    {
        owner.selectedRow = -1;
        repaint();
        return;
    }

    auto* node = owner.rows[(size_t) row].node;
    if (node == nullptr)
        return;

    if (node->kind == Node::root || node->kind == Node::folder)
    {
        owner.selectedRow = row;
        owner.toggleRow (row);
    }
    else
    {
        owner.selectedRow = row;
        repaint();
        owner.activateRow (row);
    }
}

void BrowserPanel::ListComp::mouseUp (const juce::MouseEvent&) {}

void BrowserPanel::ListComp::mouseDoubleClick (const juce::MouseEvent& e)
{
    const int row = owner.rowAt (e.getPosition().y);
    if (row < 0)
        return;

    auto* node = owner.rows[(size_t) row].node;
    if (node != nullptr && (node->kind == Node::plugin || node->kind == Node::sample))
    {
        owner.selectedRow = row;
        repaint();
        owner.activateRow (row);
    }
}
