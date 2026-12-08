#include "AudioEngine.h"

namespace
{
    struct SineSound : public juce::SynthesiserSound
    {
        bool appliesToNote(int) override    { return true; }
        bool appliesToChannel(int) override { return true; }
    };

    /** A tiny band-limited-friendly sine voice with a soft AD envelope. */
    struct SineVoice : public juce::SynthesiserVoice
    {
        bool canPlaySound(juce::SynthesiserSound* sound) override
        {
            return dynamic_cast<SineSound*>(sound) != nullptr;
        }

        void startNote(int midiNote, float velocity,
                       juce::SynthesiserSound*, int) override
        {
            frequency = juce::MidiMessage::getMidiNoteInHertz(midiNote);
            level = velocity * 0.35f;
            tailOff = 0.0f;
            phase = 0.0;
        }

        void stopNote(float, bool allowTailOff) override
        {
            if (allowTailOff)
            {
                tailOff = 1.0f;
            }
            else
            {
                clearCurrentNote();
                level = 0.0f;
            }
        }

        void pitchWheelMoved(int) override {}
        void controllerMoved(int, int) override {}

        void renderNextBlock(juce::AudioBuffer<float>& outputBuffer,
                             int startSample, int numSamples) override
        {
            if (level <= 0.0f)
                return;

            const double phaseDelta = (frequency * 2.0 * juce::MathConstants<double>::pi)
                                      / getSampleRate();

            for (int i = 0; i < numSamples; ++i)
            {
                const float sample = (float) (std::sin(phase) * level);

                for (int ch = 0; ch < outputBuffer.getNumChannels(); ++ch)
                    outputBuffer.addSample(ch, startSample + i, sample);

                phase += phaseDelta;
                if (phase > 2.0 * juce::MathConstants<double>::pi)
                    phase -= 2.0 * juce::MathConstants<double>::pi;

                if (tailOff > 0.0f)
                {
                    level *= 0.9995f;
                    if (level < 0.0001f)
                    {
                        level = 0.0f;
                        tailOff = 0.0f;
                        clearCurrentNote();
                        break;
                    }
                }
            }
        }

        double phase = 0.0;
        double frequency = 440.0;
        float level = 0.0f;
        float tailOff = 0.0f;
    };
}

AudioEngine::AudioEngine()
{
    for (int i = 0; i < 16; ++i)
        synth.addVoice(new SineVoice());

    synth.addSound(new SineSound());

#if JUCE_PLUGINHOST_VST3
    formatManager.addFormat(std::make_unique<juce::VST3PluginFormat>());
#endif
}

void AudioEngine::prepare(double sampleRate, int blockSize)
{
    currentSampleRate = sampleRate;
    currentBlockSize = blockSize;
    synth.setCurrentPlaybackSampleRate(sampleRate);

    if (plugin != nullptr)
        plugin->prepareToPlay(sampleRate, blockSize);
}

void AudioEngine::release()
{
    if (plugin != nullptr)
        plugin->releaseResources();
}

void AudioEngine::process(juce::AudioBuffer<float>& buffer, juce::MidiBuffer& midi)
{
    buffer.clear();

    keyboardState.processNextMidiBuffer(midi, 0, buffer.getNumSamples(), true);

    if (plugin != nullptr)
        plugin->processBlock(buffer, midi);
    else
        synth.renderNextBlock(buffer, midi, 0, buffer.getNumSamples());

    if (masterGain != 0.8f)
        buffer.applyGain(masterGain / 0.8f);
}

bool AudioEngine::loadPlugin(const juce::File& pluginFile, juce::String& errorMessage)
{
    if (! pluginFile.exists())
    {
        errorMessage = "Plugin file does not exist: " + pluginFile.getFullPathName();
        return false;
    }

    juce::OwnedArray<juce::PluginDescription> found;
    juce::AudioPluginFormat* format = nullptr;

    for (auto* f : formatManager.getFormats())
    {
        if (f->fileMightContainThisPluginType(pluginFile.getFullPathName()))
        {
            format = f;
            f->findAllTypesForFile(found, pluginFile.getFullPathName());
            if (! found.isEmpty())
                break;
        }
    }

    if (format == nullptr || found.isEmpty())
    {
        errorMessage = "No hostable plugin found in " + pluginFile.getFileName();
        return false;
    }

    juce::String createError;
    auto instance = formatManager.createPluginInstance(*found[0],
                                                       currentSampleRate,
                                                       currentBlockSize,
                                                       createError);
    if (instance == nullptr)
    {
        errorMessage = createError.isNotEmpty() ? createError : "Could not instantiate plugin";
        return false;
    }

    if (plugin != nullptr)
        plugin->releaseResources();

    plugin = std::move(instance);
    plugin->prepareToPlay(currentSampleRate, currentBlockSize);
    loadedPluginName = plugin->getName();
    return true;
}

void AudioEngine::unloadPlugin()
{
    if (plugin != nullptr)
        plugin->releaseResources();

    plugin.reset();
    loadedPluginName.clear();
}
