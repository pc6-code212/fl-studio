#include "AudioEngine.h"
#include <cmath>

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

    sampleFormats.registerBasicFormats();

#if JUCE_PLUGINHOST_VST3
    formatManager.addFormat(std::make_unique<juce::VST3PluginFormat>());
#endif

#if JUCE_PLUGINHOST_VST
    formatManager.addFormat(std::make_unique<juce::VSTPluginFormat>());
#endif
}

void AudioEngine::prepare(double sampleRate, int blockSize)
{
    currentSampleRate = sampleRate;
    currentBlockSize = blockSize;
    synth.setCurrentPlaybackSampleRate(sampleRate);
    stepPosition = 0.0;
    wasPlaying = false;
    patternHeld.fill(0);

    if (plugin != nullptr)
        plugin->prepareToPlay(sampleRate, blockSize);
}

void AudioEngine::release()
{
    if (plugin != nullptr)
        plugin->releaseResources();
}

void AudioEngine::scheduleRange(const PatternSequence& seq, double from, double to,
                                double baseSample, double samplesPerStep, int numSamples,
                                juce::MidiBuffer& midi)
{
    const auto clampOffset = [numSamples] (double base, double steps, double sps)
    {
        const double off = base + steps * sps;
        return juce::jlimit (0, juce::jmax (0, numSamples - 1), juce::roundToInt (off));
    };

    for (const auto& n : seq.notes)
    {
        if (n.note < 0 || n.note > 127)
            continue;

        const double startStep = (double) n.start;
        const double endStep   = (double) (n.start + juce::jmax (1, n.length));

        if (startStep >= from && startStep < to)
        {
            const int offset = clampOffset (baseSample, startStep - from, samplesPerStep);
            const auto vel = (juce::uint8) juce::jlimit (1, 127,
                                   juce::roundToInt (n.velocity * 127.0f));
            midi.addEvent (juce::MidiMessage::noteOn (1, n.note, vel), offset);
            ++patternHeld[(size_t) n.note];
        }

        if (endStep > from && endStep <= to)
        {
            const int offset = clampOffset (baseSample, endStep - from, samplesPerStep);
            midi.addEvent (juce::MidiMessage::noteOff (1, n.note), offset);
            if (patternHeld[(size_t) n.note] > 0)
                --patternHeld[(size_t) n.note];
        }
    }
}

void AudioEngine::scheduleBlock(const PatternSequence& seq, juce::MidiBuffer& midi,
                                int numSamples)
{
    const int total = juce::jmax (1, seq.totalSteps);

    // 48 steps per bar over 4 beats -> 12 steps per beat.
    const double stepsPerBeat = 12.0;
    const double stepsPerSecond = juce::jmax (0.001, (tempo.load() / 60.0) * stepsPerBeat);
    const double samplesPerStep = currentSampleRate / stepsPerSecond;

    double cur = std::fmod (stepPosition, (double) total);
    if (cur < 0.0)
        cur += total;

    double remaining = (double) numSamples;
    double baseSample = 0.0;
    int guard = 0;

    while (remaining > 1.0e-6 && guard++ < 64)
    {
        const double segSteps = juce::jmin ((double) total - cur, remaining / samplesPerStep);
        if (segSteps <= 1.0e-9)
            break;

        scheduleRange (seq, cur, cur + segSteps, baseSample, samplesPerStep, numSamples, midi);

        const double segSamples = segSteps * samplesPerStep;
        baseSample += segSamples;
        remaining  -= segSamples;
        cur        += segSteps;
        if (cur >= (double) total - 1.0e-9)
            cur -= (double) total;
    }

    stepPosition = cur;
}

void AudioEngine::process(juce::AudioBuffer<float>& buffer, juce::MidiBuffer& midi)
{
    buffer.clear();

    const int numSamples = buffer.getNumSamples();
    const bool nowPlaying = playing.load();

    if (nowPlaying && ! wasPlaying)
        stepPosition = 0.0;

    if (! nowPlaying && wasPlaying)
    {
        for (int n = 0; n < 128; ++n)
            if (patternHeld[(size_t) n] > 0)
            {
                midi.addEvent (juce::MidiMessage::noteOff (1, n), 0);
                patternHeld[(size_t) n] = 0;
            }
    }
    wasPlaying = nowPlaying;

    keyboardState.processNextMidiBuffer(midi, 0, numSamples, true);

    if (nowPlaying)
        if (auto seq = sequence.load())
            scheduleBlock (*seq, midi, numSamples);

    if (plugin != nullptr)
        plugin->processBlock(buffer, midi);
    else
        synth.renderNextBlock(buffer, midi, 0, numSamples);

    mixSample(buffer, numSamples);

    if (masterGain != 0.8f)
        buffer.applyGain(masterGain / 0.8f);
}

void AudioEngine::mixSample(juce::AudioBuffer<float>& buffer, int numSamples)
{
    if (! samplePlaying.load())
        return;

    auto data = sampleData.load();
    if (data == nullptr || data->buffer.getNumSamples() == 0)
    {
        samplePlaying.store(false);
        return;
    }

    if (sampleRestart.exchange(false))
        samplePosition = 0.0;

    const auto& source = data->buffer;
    const int sourceLength = source.getNumSamples();
    const int sourceChannels = source.getNumChannels();
    const int outChannels = buffer.getNumChannels();
    const double ratio = (data->sourceRate > 0.0 ? data->sourceRate : currentSampleRate)
                         / currentSampleRate;

    for (int i = 0; i < numSamples; ++i)
    {
        const auto index = (int) samplePosition;
        if (index >= sourceLength)
        {
            samplePlaying.store(false);
            break;
        }

        for (int ch = 0; ch < outChannels; ++ch)
            buffer.addSample(ch, i,
                             source.getSample (juce::jmin (ch, sourceChannels - 1), index) * 0.9f);

        samplePosition += ratio;
    }

    if (samplePosition >= (double) sourceLength)
        samplePlaying.store(false);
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
        const auto ext = pluginFile.getFileExtension().toLowerCase();
        if (ext == ".dll" || ext == ".vst")
            errorMessage = "VST2 plugins need the VST2 SDK (not installed): "
                           + pluginFile.getFileName();
        else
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

bool AudioEngine::loadSample(const juce::File& sampleFile, juce::String& errorMessage)
{
    if (! sampleFile.existsAsFile())
    {
        errorMessage = "Sample not found: " + sampleFile.getFileName();
        return false;
    }

    std::unique_ptr<juce::AudioFormatReader> reader (sampleFormats.createReaderFor (sampleFile));
    if (reader == nullptr)
    {
        errorMessage = "Unsupported sample format: " + sampleFile.getFileName();
        return false;
    }

    const auto length = (int) reader->lengthInSamples;
    const auto channels = (int) reader->numChannels;

    if (length <= 0 || channels <= 0)
    {
        errorMessage = "Empty sample: " + sampleFile.getFileName();
        return false;
    }

    auto data = std::make_shared<SampleData>();
    data->sourceRate = reader->sampleRate > 0.0 ? reader->sampleRate : currentSampleRate;
    data->buffer.setSize (channels, length);
    reader->read (&data->buffer, 0, length, 0, true, true);

    sampleData.store (std::shared_ptr<const SampleData> (std::move (data)));
    loadedSampleName = sampleFile.getFileName();
    samplePlaying.store(false);
    sampleRestart.store(true);
    return true;
}

void AudioEngine::previewSample()
{
    if (sampleData.load() == nullptr)
        return;

    sampleRestart.store(true);
    samplePlaying.store(true);
}

void AudioEngine::stopSample()
{
    samplePlaying.store(false);
}
