#pragma once

#include <JuceHeader.h>
#include "Theme.h"
#include "DawnPanel.h"
#include <memory>
#include <vector>

class AudioEngine;

/**
    Left-hand browser: an expandable tree rooted at "Plugins" and "Samples",
    populated by scanning the project's samples folder. Pressing a folder
    reveals its options; clicking a plugin hosts it, clicking a sample previews it.
*/
class BrowserPanel : public DawnPanel
{
public:
    explicit BrowserPanel (AudioEngine& engine);
    ~BrowserPanel() override;

protected:
    void paintBody (juce::Graphics& g, juce::Rectangle<int> area) override;
    void resizedBody (juce::Rectangle<int> area) override;

private:
    struct Node
    {
        enum Kind { root, folder, plugin, sample };

        juce::String name;
        juce::File file;
        Kind kind = folder;
        bool expanded = false;
        std::vector<std::unique_ptr<Node>> children;
    };

    struct Row
    {
        Node* node = nullptr;
        int depth = 0;
    };

    class ListComp : public juce::Component
    {
    public:
        explicit ListComp (BrowserPanel& o) : owner (o) {}
        void paint (juce::Graphics& g) override;
        void mouseDown (const juce::MouseEvent& e) override;
        void mouseUp (const juce::MouseEvent& e) override;
        void mouseDoubleClick (const juce::MouseEvent& e) override;

    private:
        BrowserPanel& owner;
    };

    void rebuild();
    void scanInto (Node& parent, const juce::File& dir, Node::Kind leafKind);
    void flatten (Node& node, int depth);
    void updateListSize();
    int rowAt (int y) const;
    void toggleRow (int row);
    void activateRow (int row);
    static juce::File locateSamplesRoot();

    static constexpr int rowHeight = 22;

    AudioEngine& engine;

    Node root;
    std::vector<Row> rows;
    int selectedRow = -1;

    juce::Viewport viewport;
    ListComp list { *this };
    juce::TextButton refreshButton { "Refresh" };
    juce::Label statusLabel;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR (BrowserPanel)
};
