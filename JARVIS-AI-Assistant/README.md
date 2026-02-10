# JARVIS — Voice-Activated AI Assistant for macOS

> *"Sometimes you gotta run before you can walk."* — Tony Stark

**Created by Vihaan** · February 2025 · Kolkata, India

JARVIS is a voice-activated AI assistant for macOS, inspired by Tony Stark's AI companion from Iron Man. It runs as a background service, listens for the wake word "Jarvis", and uses Claude (by Anthropic) to understand and respond to voice commands.

Say **"Jarvis, open Safari"** and it opens Safari. Say **"Jarvis, what's the weather?"** and it tells you. It controls your Mac, remembers things, and responds with the personality of a loyal British butler.

---

## Features

- **Voice Activation** — Say "Jarvis" followed by any command
- **AI-Powered** — Uses Claude API for natural conversation and intelligence
- **Mac Control** — Open apps, set volume, run shell commands, send notifications
- **Persistent Memory** — Remembers facts across sessions ("Remember I have a test on Monday")
- **Clipboard Intelligence** — "What did I just copy?"
- **Background Daemon** — Runs silently, starts on login
- **Voice Enrollment** — Learns your voice for speaker identification
- **Google Speech Recognition** — Accurate voice-to-text
- **Word Correction** — Fixes common mishearings (e.g., "society" → "safari")
- **British Daniel Voice** — Speaks with macOS Daniel voice for authentic JARVIS feel

## Requirements

- macOS (tested on macOS Sonoma / Apple Silicon)
- Python 3.10+
- Anthropic API key ([get one here](https://console.anthropic.com))
- Microphone access

## Quick Start

```bash
# Clone the repo
git clone https://github.com/YOUR_USERNAME/JARVIS-AI-Assistant.git
cd JARVIS-AI-Assistant

# Run setup (installs packages, configures API key, enrolls voice)
python3 jarvis.py setup
```

Setup will walk you through:
1. Entering your Anthropic API key
2. Setting your name
3. Installing required Python packages
4. Voice enrollment (optional)
5. Installing as a background service (optional)

## Usage

```bash
# Voice mode — say "Jarvis" + command
jarvis

# Send a text command
jarvis say "what time is it"

# Text chat mode
jarvis chat

# Start/stop background service
jarvis start
jarvis stop
jarvis restart
jarvis status

# Voice enrollment
jarvis enroll

# View/change config
jarvis config
jarvis config voice Daniel
jarvis config speech_rate 190
```

## Voice Commands

Once running, just say **"Jarvis"** followed by:

| Command | What it does |
|---------|-------------|
| "Open Safari" | Opens Safari |
| "Open YouTube" | Opens youtube.com |
| "Set volume to 50" | Sets system volume |
| "What time is it?" | Tells you the time |
| "Remember I have a test Friday" | Saves to memory |
| "What do you remember?" | Lists saved memories |
| "What did I copy?" | Reads clipboard |
| "Send a notification saying lunch is ready" | macOS notification |
| Any question | Answered by Claude AI |

## How It Works

1. **Wake Word Detection** — Continuously records 5-second chunks and transcribes them looking for "Jarvis"
2. **Speech-to-Text** — Uses Google Speech Recognition API for accurate transcription
3. **AI Processing** — Sends the command to Claude API with system context (time, battery, memory)
4. **Action Execution** — Claude responds with text and optional JSON action blocks that JARVIS executes
5. **Text-to-Speech** — Speaks the response using macOS `say` command with British Daniel voice

## Project Structure

```
jarvis.py          # Main script — everything in one file
~/.jarvis/         # Created on first run
  config.json      # Settings and API key
  memory.json      # Persistent memory
  history.json     # Conversation history
  voice_profile.json  # Voice enrollment data
  jarvis.log       # Logs
```

## Configuration

| Setting | Default | Description |
|---------|---------|-------------|
| `voice` | Daniel | macOS voice name |
| `speech_rate` | 195 | Words per minute |
| `wake_word` | jarvis | What to listen for |
| `listen_timeout` | 10 | Seconds to listen for command |
| `energy_threshold` | 0.008 | Mic sensitivity |
| `auto_speak` | true | Speak responses aloud |
| `beep_on_wake` | true | Play sound on wake word |

## Dependencies

- `sounddevice` — Audio recording
- `numpy` — Audio processing
- `SpeechRecognition` — Google Speech-to-Text

Installed automatically during setup.

## Origin Story

This project started in February 2025 as a weekend experiment: *"Can I build my own JARVIS?"*

What began as a simple script to open apps by voice turned into a full AI assistant with memory, personality, and Mac control. Built with Python, the Anthropic Claude API, and a lot of debugging sessions at 2am.

Fun fact: My mom wrote a paper about a similar concept called "Mayi" back in 2008 — a personalized computer servant — years before Siri or Alexa existed. I guess it runs in the family.

## License

MIT License — feel free to use, modify, and build upon this.

## Acknowledgments

- [Anthropic](https://anthropic.com) for the Claude API
- Iron Man / Marvel for the inspiration
- My mom Dimple, for imagining this 17 years before I built it

---

*Built with ❤️ and Python in Kolkata*
