#pragma once

#include <JuceHeader.h>
#include <map>

/**
    FL Studio's "typing keyboard to piano" layout.

    The lower row (Z .. /) plays one octave starting on C, the upper row (Q .. ])
    continues an octave up, with the sharps sitting on the row above each letter
    row. Notes are relative to a base octave of C5 (MIDI note 60), matching FL.
*/
namespace FlKeys
{
    struct Key { char key; int offset; };

    inline int noteForOffset (int offset) noexcept { return 12 * 5 + offset; }

    inline const juce::Array<Key>& mapping()
    {
        static const juce::Array<Key> m = []
        {
            juce::Array<Key> a;
            // lower row: white keys
            a.add ({ 'z', 0 });  a.add ({ 'x', 2 });  a.add ({ 'c', 4 });
            a.add ({ 'v', 5 });  a.add ({ 'b', 7 });  a.add ({ 'n', 9 });  a.add ({ 'm', 11 });
            // lower row: black keys
            a.add ({ 's', 1 });  a.add ({ 'd', 3 });  a.add ({ 'g', 6 });
            a.add ({ 'h', 8 });  a.add ({ 'j', 10 });
            // lower row tail (,, L, ., ;, /) continues the octave upward
            a.add ({ ',', 12 }); a.add ({ 'l', 13 }); a.add ({ '.', 14 });
            a.add ({ ';', 15 }); a.add ({ '/', 16 });

            // upper row: white keys (one octave up)
            a.add ({ 'q', 12 }); a.add ({ 'w', 14 }); a.add ({ 'e', 16 });
            a.add ({ 'r', 17 }); a.add ({ 't', 19 }); a.add ({ 'y', 21 }); a.add ({ 'u', 23 });
            // upper row: black keys
            a.add ({ '2', 13 }); a.add ({ '3', 15 }); a.add ({ '5', 18 });
            a.add ({ '6', 20 }); a.add ({ '7', 22 });
            // upper row tail (I, 9, O, 0, P, [, =, ]) continues to G
            a.add ({ 'i', 24 }); a.add ({ '9', 25 }); a.add ({ 'o', 26 });
            a.add ({ '0', 27 }); a.add ({ 'p', 28 }); a.add ({ '[', 29 });
            a.add ({ '=', 30 }); a.add ({ ']', 31 });
            return a;
        }();
        return m;
    }

    /** Maps each playable note to the first typing key that reaches it. */
    inline const std::map<int, juce::String>& noteLabels()
    {
        static const std::map<int, juce::String> labels = []
        {
            std::map<int, juce::String> m;
            for (const auto& k : mapping())
            {
                const int note = noteForOffset (k.offset);
                if (m.find (note) != m.end())
                    continue;

                juce::String s (juce::String::charToString ((juce::juce_wchar) k.key));
                m[note] = s.toUpperCase();
            }
            return m;
        }();
        return labels;
    }
}
