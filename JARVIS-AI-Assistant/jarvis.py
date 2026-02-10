#!/usr/bin/env python3
"""
JARVIS — Voice-Activated AI Assistant for macOS
Created by Vihaan (2025)
https://github.com/YOUR_USERNAME/JARVIS-AI-Assistant
"""

import os, sys, json, time, signal, subprocess, datetime, re, logging
import queue, threading, tempfile, wave, shutil
from pathlib import Path

# ─── Paths ───────────────────────────────────────────────────────────────────
JARVIS_DIR   = Path.home() / ".jarvis"
CONFIG_FILE  = JARVIS_DIR / "config.json"
MEMORY_FILE  = JARVIS_DIR / "memory.json"
HISTORY_FILE = JARVIS_DIR / "history.json"
LOG_FILE     = JARVIS_DIR / "jarvis.log"
PID_FILE     = JARVIS_DIR / "jarvis.pid"
INPUT_FILE   = JARVIS_DIR / "input.txt"
OUTPUT_FILE  = JARVIS_DIR / "output.txt"
VOICE_FILE   = JARVIS_DIR / "voice_profile.json"

VERSION = "1.0.0"

DEFAULTS = {
    "api_key": "",
    "model": "claude-sonnet-4-20250514",
    "voice": "Daniel",
    "speech_rate": 195,
    "auto_speak": True,
    "max_history": 40,
    "wake_word": "jarvis",
    "listen_timeout": 10,
    "energy_threshold": 0.008,
    "beep_on_wake": True,
    "silence_timeout": 2.0,
    "wake_record_duration": 5,
    "owner": "",
}

# ─── Logging ─────────────────────────────────────────────────────────────────
def setup_logging():
    JARVIS_DIR.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[
            logging.FileHandler(LOG_FILE, encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ],
    )
    return logging.getLogger("JARVIS")

log = setup_logging()

# ─── Config ──────────────────────────────────────────────────────────────────
def load_json(path, default):
    try:
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        pass
    return default

def save_json(path, data):
    JARVIS_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

def load_config():
    c = DEFAULTS.copy()
    c.update(load_json(CONFIG_FILE, {}))
    return c

def save_config(c):
    save_json(CONFIG_FILE, c)

def load_memory():
    return load_json(MEMORY_FILE, {"facts": [], "preferences": {}})

def save_memory(m):
    save_json(MEMORY_FILE, m)

def load_history():
    return load_json(HISTORY_FILE, [])

def save_history(h):
    save_json(HISTORY_FILE, h)

# ─── System Info ─────────────────────────────────────────────────────────────
def sysinfo():
    try:
        user = os.environ.get("USER", "user")
        host = subprocess.run(["hostname"], capture_output=True, text=True, timeout=3).stdout.strip()
        batt_out = subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True, timeout=3).stdout
        batt = re.search(r"(\d+)%", batt_out)
        batt_str = f" | Battery: {batt.group(1)}%" if batt else ""
        vol_out = subprocess.run(
            ["osascript", "-e", "output volume of (get volume settings)"],
            capture_output=True, text=True, timeout=3,
        ).stdout.strip()
        vol_str = f" | Volume: {vol_out}%" if vol_out else ""
        return f"macOS | {user}@{host}{batt_str}{vol_str}"
    except Exception:
        return "macOS"

# ─── System Prompt ───────────────────────────────────────────────────────────
SYSTEM_PROMPT = """You are JARVIS — a voice-activated AI assistant for macOS.
You are modeled after JARVIS from Iron Man: loyal, elegant, precise, with understated British wit.

RULES:
- ALWAYS address the user as "sir" — NEVER say dude, bro, man, buddy, mate, pal
- Keep responses to 1-2 sentences max (this is spoken aloud)
- No markdown, no bullet points — plain spoken English only
- Be warm but professional
- Never read out JSON action blocks

CAPABILITIES — include action JSON when user asks to DO something:
{"action":"shell","command":"<shell command>"}
{"action":"open","target":"<app name or URL>"}
{"action":"notify","title":"JARVIS","message":"<text>"}
{"action":"clipboard","text":"<text to copy>"}
{"action":"volume","level":<0-100>}

Only use actions when asked to DO things. Normal conversation = just talk.

Current time: <<DATETIME>>
System: <<SYSINFO>>
Memories: <<MEMORY>>"""

# ─── Shell / Mac Control ─────────────────────────────────────────────────────
def shell_run(cmd, timeout=30):
    log.info(f"$ {cmd}")
    try:
        r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout)
        out = r.stdout.strip()
        if r.returncode != 0 and r.stderr.strip():
            out += "\n" + r.stderr.strip()
        return out or "(done)"
    except subprocess.TimeoutExpired:
        return "(timed out)"
    except Exception as e:
        return f"(error: {e})"

def speak(text, voice="Daniel", rate=195):
    t = re.sub(r'\{[^}]*"action"[^}]*\}', '', text)
    t = re.sub(r'```[\s\S]*?```', 'some code', t)
    t = re.sub(r'https?://\S+', 'a link', t)
    t = re.sub(r'[{}\[\]"`*#_~]', '', t).strip()[:500]
    if not t:
        return
    log.info(f"Speaking: {t[:60]}...")
    subprocess.run(
        ["say", "-v", voice, "-r", str(rate), t],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )

def beep():
    subprocess.Popen(
        ["afplay", "/System/Library/Sounds/Tink.aiff"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )

def notify(title, message):
    msg = message.replace('"', '\\"')[:200]
    subprocess.Popen(
        ["osascript", "-e", f'display notification "{msg}" with title "{title}" sound name "Glass"'],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )

def set_clipboard(text):
    p = subprocess.Popen(["pbcopy"], stdin=subprocess.PIPE)
    p.communicate(text.encode())

def get_clipboard():
    return subprocess.run(["pbpaste"], capture_output=True, text=True, timeout=3).stdout

def set_volume(level):
    level = max(0, min(100, int(level)))
    shell_run(f"osascript -e 'set volume output volume {level}'")

def open_target(target):
    if target.startswith("http"):
        shell_run(f"open '{target}'")
    else:
        shell_run(f"open -a '{target}' 2>/dev/null || open '{target}'")

# ─── Action Runner ───────────────────────────────────────────────────────────
def run_actions(response, cfg):
    for match in re.finditer(r'\{[^{}]*"action"\s*:\s*"[^"]+?"[^{}]*\}', response):
        try:
            act = json.loads(match.group())
            a = act["action"]
            if a == "shell":
                result = shell_run(act["command"])
                log.info(f"Shell: {result[:100]}")
            elif a == "open":
                open_target(act["target"])
            elif a == "notify":
                notify(act.get("title", "JARVIS"), act.get("message", ""))
            elif a == "clipboard":
                set_clipboard(act["text"])
            elif a == "volume":
                set_volume(act["level"])
        except Exception as e:
            log.warning(f"Action error: {e}")

# ─── Claude API ──────────────────────────────────────────────────────────────
def ask_claude(messages, cfg, mem):
    import urllib.request, urllib.error

    key = cfg.get("api_key", "")
    if not key:
        return "I need an API key to function, sir. Please set one in the config."

    now = datetime.datetime.now().strftime("%A %B %d, %Y at %I:%M %p")
    mem_str = "; ".join(mem.get("facts", [])[-20:]) or "Nothing yet"

    system = (
        SYSTEM_PROMPT
        .replace("<<DATETIME>>", now)
        .replace("<<SYSINFO>>", sysinfo())
        .replace("<<MEMORY>>", mem_str)
    )

    body = json.dumps({
        "model": cfg.get("model", "claude-sonnet-4-20250514"),
        "max_tokens": 1024,
        "system": system,
        "messages": messages[-cfg.get("max_history", 40) * 2:],
    }).encode()

    req = urllib.request.Request(
        "https://api.anthropic.com/v1/messages",
        data=body,
        headers={
            "Content-Type": "application/json",
            "x-api-key": key,
            "anthropic-version": "2023-06-01",
        },
    )

    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            d = json.loads(r.read())
            return "".join(b["text"] for b in d.get("content", []) if b.get("type") == "text")
    except urllib.error.HTTPError as e:
        log.error(f"API {e.code}")
        if e.code == 401:
            return "API authentication failed, sir. Check your key."
        elif e.code == 429:
            return "Rate limited, sir. Give me a moment."
        return f"API error {e.code}, sir."
    except Exception as e:
        log.error(f"API: {e}")
        return f"Connection issue, sir. Error: {e}"

# ─── Voice Listener (Google Speech Recognition) ─────────────────────────────
class VoiceListener:
    def __init__(self, cfg):
        self.cfg = cfg
        self.sr = 16000
        self.voice_profile = None
        if VOICE_FILE.exists():
            self.voice_profile = load_json(VOICE_FILE, None)
        log.info("Voice engine ready (Google Speech)")

    def _record(self, dur=3):
        import sounddevice as sd
        audio = sd.rec(int(dur * self.sr), samplerate=self.sr, channels=1, dtype="int16")
        sd.wait()
        return audio

    def _energy(self, audio):
        import numpy as np
        a = audio.flatten().astype(np.float32) / 32768.0
        return float(np.sqrt(np.mean(a ** 2)))

    def _transcribe(self, audio):
        import speech_recognition as sr_lib

        tmp = tempfile.mktemp(suffix=".wav")
        try:
            with wave.open(tmp, "w") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(self.sr)
                wf.writeframes(audio.tobytes())
            r = sr_lib.Recognizer()
            with sr_lib.AudioFile(tmp) as src:
                ad = r.record(src)
            return r.recognize_google(ad).lower()
        except sr_lib.UnknownValueError:
            return ""
        except Exception as e:
            log.warning(f"STT: {e}")
            return ""
        finally:
            try:
                os.remove(tmp)
            except Exception:
                pass

    def listen_for_wake(self):
        wake = self.cfg.get("wake_word", "jarvis").lower()
        dur = self.cfg.get("wake_record_duration", 5)
        threshold = self.cfg.get("energy_threshold", 0.008)

        while True:
            audio = self._record(dur=dur)
            if self._energy(audio) < threshold:
                continue
            text = self._transcribe(audio)
            if not text:
                continue
            log.info(f"Heard: {text}")
            if wake in text:
                log.info(f"WAKE: {text}")
                after = text.split(wake, 1)[1].strip()
                if after and len(after) > 8:
                    return after
                elif after:
                    if self.cfg.get("beep_on_wake", True):
                        beep()
                    more = self.listen_for_command(timeout=6)
                    return (after + " " + more).strip() if more else after
                else:
                    return True

    def listen_for_command(self, timeout=None):
        to = timeout or self.cfg.get("listen_timeout", 10)
        log.info(f"Listening ({to}s)...")
        audio = self._record(dur=to)
        text = self._transcribe(audio)
        log.info(f"Command: '{text}'")
        return text

    @staticmethod
    def enroll():
        import sounddevice as sd
        import numpy as np

        sr = 16000
        feats = []
        phrases = ["Hey Jarvis how are you", "Jarvis open Safari please", "Jarvis what is the time"]

        print(f"\n  JARVIS — Voice Enrollment\n")
        for i in range(3):
            input(f"  Sample {i + 1}/3 — say: \"{phrases[i]}\" [Enter, then speak]")
            print("  Recording 4 seconds...")
            audio = sd.rec(int(4 * sr), samplerate=sr, channels=1, dtype="int16")
            sd.wait()
            a = audio.flatten().astype(np.float32) / 32768.0
            zcr = float(np.mean(np.abs(np.diff(np.sign(a))))) / 2
            fft_vals = np.abs(np.fft.rfft(a))
            freqs = np.fft.rfftfreq(len(a), 1.0 / sr)
            total = np.sum(fft_vals)
            cent = float(np.sum(freqs * fft_vals) / total) if total > 0 else 0
            feats.append({"zcr": zcr, "centroid": cent})
            print("  Got it!\n")

        all_zcr = [f["zcr"] for f in feats]
        all_cent = [f["centroid"] for f in feats]

        profile = {
            "zcr": float(np.mean(all_zcr)),
            "centroid": float(np.mean(all_cent)),
            "zcr_tol": float(max(np.max(all_zcr) - np.min(all_zcr), 0.08) + 0.04),
            "cent_tol": float(max(np.max(all_cent) - np.min(all_cent), 200) + 150),
            "enrolled": datetime.datetime.now().isoformat(),
        }
        save_json(VOICE_FILE, profile)
        print("  Voice profile saved!\n")

# ─── Word Corrections ───────────────────────────────────────────────────────
CORRECTIONS = {
    "society": "safari", "safar": "safari", "suffer": "safari",
    "so far he": "safari", "so far i": "safari",
    "crome": "chrome", "crow": "chrome",
    "spot if i": "spotify", "spot a fly": "spotify",
    "you tube": "youtube", "u tube": "youtube",
    "what's app": "whatsapp", "watts app": "whatsapp",
    "be as code": "vs code", "v s code": "vs code",
    "mine craft": "minecraft", "mind craft": "minecraft",
    "turned on": "terminal", "term a null": "terminal",
    "find her": "finder", "this cord": "discord",
    "tell a gram": "telegram",
    "net flicks": "netflix",
}

def fix_hearing(text):
    t = text.lower()
    for wrong, right in CORRECTIONS.items():
        t = t.replace(wrong, right)
    t = re.sub(r'open\s+(so[a-z]*y|saf[a-z]*|suf[a-z]*)', 'open safari', t)
    t = re.sub(r'open\s+(cro[a-z]*|crow[a-z]*)', 'open chrome', t)
    return t

# ─── Main JARVIS Class ──────────────────────────────────────────────────────
class Jarvis:
    def __init__(self):
        JARVIS_DIR.mkdir(parents=True, exist_ok=True)
        self.cfg = load_config()
        self.mem = load_memory()
        self.hist = load_history()
        self.running = True
        PID_FILE.write_text(str(os.getpid()))
        signal.signal(signal.SIGTERM, self._quit)
        signal.signal(signal.SIGINT, self._quit)

    def _quit(self, *_):
        log.info("Shutting down...")
        self.running = False
        save_history(self.hist)
        save_memory(self.mem)
        PID_FILE.unlink(missing_ok=True)
        sys.exit(0)

    def remember(self, fact):
        facts = self.mem.setdefault("facts", [])
        if fact not in facts:
            facts.append(fact)
            self.mem["facts"] = facts[-100:]
            save_memory(self.mem)

    def process(self, text):
        text = text.strip()
        if not text:
            return None

        text = fix_hearing(text)
        log.info(f"Processing: {text}")
        low = text.lower()

        if low in ("quit", "exit", "bye", "goodbye"):
            return "__QUIT__"

        if low in ("status", "jarvis status"):
            return f"All systems operational, sir. Version {VERSION}."

        if re.match(r"^(jarvis\s+)?remember\s+", low):
            fact = re.sub(r"^(jarvis\s+)?remember\s+", "", text, flags=re.I)
            self.remember(fact)
            return "Noted and stored, sir."

        if low in ("memory", "what do you remember"):
            facts = self.mem.get("facts", [])
            if not facts:
                return "My memory banks are empty, sir."
            return "I remember: " + ", ".join(facts[-10:])

        if low in ("what did i copy", "clipboard"):
            clip = get_clipboard()
            return f"Your clipboard contains: {clip[:200]}" if clip else "Clipboard is empty, sir."

        # Send to Claude
        self.hist.append({"role": "user", "content": text})
        response = ask_claude(self.hist, self.cfg, self.mem)
        self.hist.append({"role": "assistant", "content": response})

        max_h = self.cfg.get("max_history", 40) * 2
        if len(self.hist) > max_h:
            self.hist = self.hist[-max_h:]
        save_history(self.hist)

        run_actions(response, self.cfg)

        if self.cfg.get("auto_speak", True):
            speak(response, self.cfg.get("voice", "Daniel"), self.cfg.get("speech_rate", 195))

        return response

    def voice_mode(self):
        print(f"\n  JARVIS v{VERSION} — Voice Mode")
        print(f"  Say '{self.cfg.get('wake_word', 'jarvis')}' + command")
        print(f"  Ctrl+C to stop\n")

        vl = VoiceListener(self.cfg)
        speak("Online and ready, sir.", self.cfg.get("voice", "Daniel"))
        notify("JARVIS", "Voice mode active")

        while self.running:
            try:
                result = vl.listen_for_wake()
                if result is True:
                    if self.cfg.get("beep_on_wake", True):
                        beep()
                    cmd = vl.listen_for_command()
                elif isinstance(result, str):
                    cmd = result
                else:
                    continue

                if not cmd:
                    speak("Yes, sir?", self.cfg.get("voice", "Daniel"))
                    cmd = vl.listen_for_command(timeout=6)

                if not cmd:
                    speak("Didn't catch that, sir.", self.cfg.get("voice", "Daniel"))
                    continue

                print(f"  You > {cmd}")
                resp = self.process(cmd)
                if resp == "__QUIT__":
                    speak("Goodbye, sir.", self.cfg.get("voice", "Daniel"))
                    self._quit()
                if resp:
                    print(f"  JARVIS > {resp}\n")

            except KeyboardInterrupt:
                speak("Goodbye, sir.", self.cfg.get("voice", "Daniel"))
                self._quit()
            except Exception as e:
                log.error(f"Voice: {e}")
                time.sleep(2)

    def daemon_mode(self):
        log.info("Daemon started")
        notify("JARVIS", "Running in background")

        ti = threading.Thread(target=self._text_input_loop, daemon=True)
        ti.start()

        try:
            vl = VoiceListener(self.cfg)
            while self.running:
                try:
                    result = vl.listen_for_wake()
                    if result is True:
                        if self.cfg.get("beep_on_wake", True):
                            beep()
                        cmd = vl.listen_for_command()
                    elif isinstance(result, str):
                        cmd = result
                    else:
                        continue

                    if not cmd:
                        speak("Yes, sir?", self.cfg.get("voice", "Daniel"))
                        cmd = vl.listen_for_command(timeout=6)
                    if not cmd:
                        continue

                    resp = self.process(cmd)
                    if resp == "__QUIT__":
                        self._quit()
                    if resp:
                        clean = re.sub(r'\{[^{}]*"action"[^{}]*\}', '', resp).strip()
                        if clean:
                            notify("JARVIS", clean[:200])
                except Exception as e:
                    log.error(f"Voice: {e}")
                    time.sleep(2)
        except Exception:
            log.warning("Voice unavailable, text-only mode")
            self._text_only_daemon()

    def _text_input_loop(self):
        while self.running:
            try:
                if INPUT_FILE.exists():
                    text = INPUT_FILE.read_text().strip()
                    if text:
                        INPUT_FILE.write_text("")
                        for line in text.splitlines():
                            line = line.strip()
                            if not line:
                                continue
                            resp = self.process(line)
                            if resp and resp != "__QUIT__":
                                OUTPUT_FILE.write_text(resp)
                time.sleep(0.3)
            except Exception as e:
                log.error(f"Text input: {e}")
                time.sleep(2)

    def _text_only_daemon(self):
        while self.running:
            try:
                if INPUT_FILE.exists():
                    text = INPUT_FILE.read_text().strip()
                    if text:
                        INPUT_FILE.write_text("")
                        for line in text.splitlines():
                            resp = self.process(line.strip())
                            if resp and resp != "__QUIT__":
                                OUTPUT_FILE.write_text(resp)
                time.sleep(0.3)
            except Exception as e:
                log.error(f"Daemon: {e}")
                time.sleep(2)

    def interactive_mode(self):
        print(f"\n  JARVIS v{VERSION} — Text Chat")
        print(f"  Type anything. 'quit' to exit.\n")
        while self.running:
            try:
                user = input("  You > ")
                resp = self.process(user)
                if resp == "__QUIT__":
                    speak("Goodbye, sir.", self.cfg.get("voice", "Daniel"))
                    self._quit()
                if resp:
                    print(f"  JARVIS > {resp}\n")
            except (EOFError, KeyboardInterrupt):
                print("")
                self._quit()

# ─── Installation ────────────────────────────────────────────────────────────
def install():
    script_dest = JARVIS_DIR / "jarvis.py"
    current = Path(__file__).resolve()
    if current != script_dest.resolve():
        shutil.copy2(current, script_dest)
        script_dest.chmod(0o755)

    bin_dir = Path.home() / ".local" / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    wrapper = bin_dir / "jarvis"
    py = sys.executable
    wrapper.write_text(f'#!/bin/bash\nexec "{py}" "{script_dest}" "$@"\n')
    wrapper.chmod(0o755)

    agents_dir = Path.home() / "Library" / "LaunchAgents"
    agents_dir.mkdir(parents=True, exist_ok=True)
    plist = agents_dir / "com.jarvis.ai.plist"

    plist.write_text(f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key><string>com.jarvis.ai</string>
    <key>ProgramArguments</key>
    <array>
        <string>{py}</string>
        <string>{script_dest}</string>
        <string>daemon</string>
    </array>
    <key>RunAtLoad</key><true/>
    <key>KeepAlive</key>
    <dict><key>SuccessfulExit</key><false/></dict>
    <key>StandardOutPath</key><string>{LOG_FILE}</string>
    <key>StandardErrorPath</key><string>{LOG_FILE}</string>
</dict>
</plist>""")

    subprocess.run(["launchctl", "unload", str(plist)], capture_output=True)
    subprocess.run(["launchctl", "load", str(plist)])
    print("  Installed with auto-start!")

def uninstall():
    plist = Path.home() / "Library" / "LaunchAgents" / "com.jarvis.ai.plist"
    if plist.exists():
        subprocess.run(["launchctl", "unload", str(plist)], capture_output=True)
        plist.unlink()
    pid = get_pid()
    if pid:
        os.kill(pid, signal.SIGTERM)
    print("  Uninstalled")

def get_pid():
    if PID_FILE.exists():
        try:
            pid = int(PID_FILE.read_text().strip())
            os.kill(pid, 0)
            return pid
        except (ProcessLookupError, ValueError):
            PID_FILE.unlink(missing_ok=True)
    return None

def send_to_daemon(msg):
    JARVIS_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_FILE.unlink(missing_ok=True)
    with open(INPUT_FILE, "a") as f:
        f.write(msg + "\n")
    for _ in range(120):
        time.sleep(0.5)
        if OUTPUT_FILE.exists():
            resp = OUTPUT_FILE.read_text().strip()
            if resp:
                OUTPUT_FILE.write_text("")
                return resp
    return "(no response)"

# ─── Setup ───────────────────────────────────────────────────────────────────
def setup():
    print(f"\n  JARVIS v{VERSION} — Setup\n")
    JARVIS_DIR.mkdir(parents=True, exist_ok=True)

    key = input("  Anthropic API key: ").strip()
    if not key:
        print("  No key provided.")
        return
    cfg = load_config()
    cfg["api_key"] = key
    save_config(cfg)
    print("  Key saved!")

    name = input("  Your name: ").strip()
    if name:
        cfg["owner"] = name
        save_config(cfg)

    print("\n  Installing packages...")
    subprocess.run(
        [sys.executable, "-m", "pip", "install", "--break-system-packages",
         "sounddevice", "numpy", "SpeechRecognition"],
        capture_output=True,
    )
    print("  Done!")

    if input("\n  Voice enrollment? (y/n): ").strip().lower() == "y":
        VoiceListener.enroll()

    if input("\n  Install as service? (y/n): ").strip().lower() == "y":
        install()

    print(f"\n  Setup complete! Try: jarvis say hello\n")

# ─── CLI ─────────────────────────────────────────────────────────────────────
def main():
    JARVIS_DIR.mkdir(parents=True, exist_ok=True)

    if len(sys.argv) < 2:
        Jarvis().voice_mode()
        return

    cmd = sys.argv[1]

    if cmd == "setup":
        setup()
    elif cmd == "install":
        install()
    elif cmd == "uninstall":
        uninstall()
    elif cmd == "daemon":
        Jarvis().daemon_mode()
    elif cmd == "voice":
        Jarvis().voice_mode()
    elif cmd in ("type", "text", "chat"):
        if cmd == "chat" and get_pid():
            print(f"\n  JARVIS Chat — 'quit' to exit\n")
            while True:
                try:
                    user = input("  You > ")
                    if user.strip().lower() in ("quit", "exit"):
                        break
                    print(f"  JARVIS > {send_to_daemon(user)}\n")
                except (EOFError, KeyboardInterrupt):
                    break
        else:
            Jarvis().interactive_mode()
    elif cmd == "enroll":
        VoiceListener.enroll()
    elif cmd == "start":
        if get_pid():
            print("  Already running!")
            return
        subprocess.Popen(
            [sys.executable, __file__, "daemon"],
            stdout=open(LOG_FILE, "a"),
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        time.sleep(1.5)
        print("  Running!" if get_pid() else f"  Failed — check {LOG_FILE}")
    elif cmd == "stop":
        pid = get_pid()
        if pid:
            os.kill(pid, signal.SIGTERM)
            print("  Stopped")
        else:
            print("  Not running")
    elif cmd == "restart":
        pid = get_pid()
        if pid:
            os.kill(pid, signal.SIGTERM)
            time.sleep(1)
        subprocess.Popen(
            [sys.executable, __file__, "daemon"],
            stdout=open(LOG_FILE, "a"),
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        time.sleep(1.5)
        print("  Restarted!" if get_pid() else "  Failed")
    elif cmd == "status":
        pid = get_pid()
        print(f"  Running (PID {pid}) v{VERSION}" if pid else "  Not running")
    elif cmd == "say":
        msg = " ".join(sys.argv[2:])
        if not msg:
            print("  Usage: jarvis say <message>")
            return
        pid = get_pid()
        if pid:
            print(f"  JARVIS > {send_to_daemon(msg)}")
        else:
            j = Jarvis()
            resp = j.process(msg)
            if resp and resp != "__QUIT__":
                print(f"  JARVIS > {resp}")
    elif cmd == "config":
        cfg = load_config()
        if len(sys.argv) == 2:
            for k, v in cfg.items():
                print(f"  {k}: {'******' if 'key' in k and v else v}")
        elif len(sys.argv) >= 4:
            k = sys.argv[2]
            v = " ".join(sys.argv[3:])
            if v.lower() in ("true", "false"):
                v = v.lower() == "true"
            elif v.isdigit():
                v = int(v)
            cfg[k] = v
            save_config(cfg)
            print(f"  {k} -> {v}")
    elif cmd == "log":
        n = int(sys.argv[2]) if len(sys.argv) > 2 else 20
        if LOG_FILE.exists():
            for line in LOG_FILE.read_text().splitlines()[-n:]:
                print(line)
    elif cmd == "version":
        print(f"  JARVIS v{VERSION}")
    elif cmd == "help":
        print(f"""
  JARVIS — Voice AI Assistant v{VERSION}

  Commands:
    jarvis              Voice mode
    jarvis setup        First-time setup
    jarvis start/stop   Start/stop daemon
    jarvis restart      Restart
    jarvis status       Check status
    jarvis say <msg>    Send command
    jarvis chat         Text chat
    jarvis enroll       Voice enrollment
    jarvis config       View/set config
    jarvis log [n]      View log
    jarvis help         This help
""")
    else:
        msg = " ".join(sys.argv[1:])
        pid = get_pid()
        if pid:
            print(f"  JARVIS > {send_to_daemon(msg)}")
        else:
            j = Jarvis()
            resp = j.process(msg)
            if resp and resp != "__QUIT__":
                print(f"  JARVIS > {resp}")


if __name__ == "__main__":
    main()
