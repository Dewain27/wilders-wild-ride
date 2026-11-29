#!/usr/bin/env python3
"""Make the real voices for Wilder's Wild Ride with ElevenLabs.

Step 1 - try voices (nothing is made for the game yet):
    export ELEVENLABS_API_KEY=your-key
    python3 make-voices.py --gal GAL_VOICE_ID --santa SANTA_VOICE_ID
  This makes two short samples in voices/samples/ and plays them.
  Don't like one? Pick another voice ID and run it again.

Step 2 - after you approve both voices:
    python3 make-voices.py --gal GAL_VOICE_ID --santa SANTA_VOICE_ID --all
  This makes every line into voices/ (for example voices/helper_start_1.mp3).
  Lines that already have a file are skipped, so you can re-run it safely.

Find voices first:
    python3 make-voices.py --find santa      (Santa voices, plays their previews)
    python3 make-voices.py --find gal        (southern female voices)
  Previews are free. Each one shows its Voice ID to use above.

Tractor horn:
    python3 make-voices.py --horn          makes 3 real horn sounds and plays them
    python3 make-voices.py --pick-horn 2   uses horn number 2 in the game

Other:  --list   prints every line and its file name (no key needed).
        --embed  builds the clips in voices/ right into wilders-wild-ride.html
                 (done automatically after --all), so the game is one file
                 you can copy anywhere, like a Chromebook.

The lines come straight from wilders-wild-ride.html, so the game and this
script always match. Only Python 3 is needed (no extra installs).
"""
import argparse, json, os, re, subprocess, sys, urllib.parse, urllib.request, urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
GAME = os.path.join(HERE, "wilders-wild-ride.html")
OUT = os.path.join(HERE, "voices")
MODEL = "eleven_multilingual_v2"
# Gal: lively and expressive. Santa: a bit steadier, still warm and jolly.
SETTINGS = {
    "helper": {"stability": 0.38, "similarity_boost": 0.8, "style": 0.55, "use_speaker_boost": True},
    "guy": {"stability": 0.4, "similarity_boost": 0.8, "style": 0.5, "use_speaker_boost": True},
    "santa": {"stability": 0.45, "similarity_boost": 0.8, "style": 0.45, "use_speaker_boost": True},
}
SAMPLES = {
    "helper": "Hey y'all! Wilder, let's get this tractor rollin'! Woo wee, look at that load! I'm prouder than a peacock!",
    "guy": "Hey y'all! Wilder, let's get this tractor rollin'! Woo wee, look at that load! Mighty fine, Wilder!",
    "santa": "Ho ho ho! Merry Christmas, Wilder! The elves need your help! Ho ho ho, that's going on the nice list!",
}


def lines():
    html = open(GAME, encoding="utf-8").read()
    m = re.search(r"/\*VOICE_START\*/(.*?)/\*VOICE_END\*/", html, re.S)
    if not m:
        sys.exit("Couldn't find the voice lines in wilders-wild-ride.html")
    voice = json.loads(m.group(1))
    for ev, whos in voice.items():
        for who, texts in whos.items():
            if who == "guy":
                continue
            for i, text in enumerate(texts):
                yield f"{who}_{ev}_{i + 1}", who, text
                if who == "helper":  # the southern guy says the gal's lines, except his own "guy" ones
                    yield f"guy_{ev}_{i + 1}", "guy", whos.get("guy", texts)[i]


API = "https://api.elevenlabs.io"
CANDS = os.path.join(OUT, "candidates.json")
FIND = {
    "santa": [{"search": "santa", "gender": "male"}, {"search": "jolly old", "gender": "male"}],
    "gal": [{"search": "southern", "gender": "female"}, {"search": "texas", "gender": "female"}, {"search": "country", "gender": "female"}],
}


def api_get(key, path):
    req = urllib.request.Request(API + path, headers={"xi-api-key": key, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


def find(key, who, count):
    seen, found = set(), []
    for q in FIND[who]:
        qs = urllib.parse.urlencode(dict(q, page_size=30, sort="cloned_by_count"))
        try:
            data = api_get(key, "/v1/shared-voices?" + qs)
        except urllib.error.HTTPError as e:
            msg = e.read().decode(errors='replace')
            if "api_key" in msg and os.path.exists(KEYFILE):
                os.remove(KEYFILE)
                msg += "\n(The saved key didn't work, so I forgot it. Run again to paste a new one.)"
            sys.exit(f"ElevenLabs said no ({e.code}): {msg[:400]}")
        for v in data.get("voices", []):
            if v["voice_id"] in seen:
                continue
            seen.add(v["voice_id"])
            found.append(v)
    found = found[:count]
    try:
        saved = json.load(open(CANDS))
    except Exception:
        saved = {}
    for v in found:
        saved[v["voice_id"]] = {"owner": v.get("public_owner_id"), "name": v.get("name")}
    os.makedirs(OUT, exist_ok=True)
    json.dump(saved, open(CANDS, "w"), indent=1)
    label = "SANTA" if who == "santa" else "SOUTHERN GAL"
    for n, v in enumerate(found, 1):
        desc = (v.get("description") or "").replace("\n", " ")[:140]
        print(f"\n#{n}  {v.get('name')}   ({label})")
        print(f"    Voice ID: {v['voice_id']}")
        print(f"    Accent: {v.get('accent') or '-'}  Age: {v.get('age') or '-'}  Used by: {v.get('cloned_by_count') or 0}")
        if desc:
            print(f"    {desc}")
        prev = v.get("preview_url")
        if prev:
            path = os.path.join(OUT, "samples", f"preview_{who}_{n}.mp3")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            try:
                urllib.request.urlretrieve(prev, path)
                print("    Playing preview...")
                play(path)
            except Exception:
                print(f"    Preview: {prev}")
    print("\nPick the number you like and use its Voice ID.")


def add_shared(key, voice_id):
    """Library voices have to be added to your account before they can talk."""
    try:
        info = json.load(open(CANDS)).get(voice_id)
    except Exception:
        info = None
    if not info or not info.get("owner"):
        return None
    body = json.dumps({"new_name": (info.get("name") or "Wilder voice")[:40]}).encode()
    req = urllib.request.Request(f"{API}/v1/voices/add/{info['owner']}/{voice_id}", data=body, method="POST",
                                 headers={"xi-api-key": key, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            new_id = json.loads(r.read()).get("voice_id")
            print(f"   (Added {info.get('name')} to your ElevenLabs voices.)")
            return new_id
    except urllib.error.HTTPError:
        return None


ADDED = {}


def speak(key, voice_id, who, text, path):
    voice_id = ADDED.get(voice_id, voice_id)
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}?output_format=mp3_44100_128"
    body = json.dumps({"text": text, "model_id": MODEL, "voice_settings": SETTINGS[who]}).encode()
    req = urllib.request.Request(url, data=body, method="POST",
                                 headers={"xi-api-key": key, "Content-Type": "application/json", "Accept": "audio/mpeg"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            data = r.read()
    except urllib.error.HTTPError as e:
        msg = e.read().decode(errors='replace')
        if e.code in (400, 404) and "voice" in msg.lower() and voice_id not in ADDED.values():
            new_id = add_shared(key, voice_id)
            if new_id:
                ADDED[voice_id] = new_id
                return speak(key, new_id, who, text, path)
        if "api_key" in msg and os.path.exists(KEYFILE):
            os.remove(KEYFILE)
            msg += "\n(The saved key didn't work, so I forgot it. Run again to paste a new one.)"
        sys.exit(f"ElevenLabs said no ({e.code}): {msg[:400]}")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def play(path):
    for cmd in (["afplay", path], ["mpg123", "-q", path], ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", path]):
        try:
            subprocess.run(cmd, check=True)
            return
        except (FileNotFoundError, subprocess.CalledProcessError):
            continue
    print(f"   (Open {path} to listen.)")


KEYFILE = os.path.join(HERE, ".elevenlabs-key")


def get_key():
    """Use ELEVENLABS_API_KEY, or a key saved earlier, or ask for it once and save it
    in .elevenlabs-key next to this script (only your Mac user can read that file)."""
    key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    if key:
        return key
    if os.path.exists(KEYFILE):
        return open(KEYFILE).read().strip()
    import getpass
    key = getpass.getpass("Paste your ElevenLabs API key (from the Create popup) and press Enter: ").strip()
    if not key:
        sys.exit("No key given.")
    fd = os.open(KEYFILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(key)
    print("Saved. You won't be asked again on this Mac (delete .elevenlabs-key to forget it).")
    return key


HORNS = [
    "Big farm tractor air horn, two loud short honks, beep beep, outdoors",
    "Old pickup truck horn honking twice, classic loud car horn, beep beep",
    "Loud deep truck horn, one honk then a second honk, real recording",
]


def make_horns(key):
    for n, prompt in enumerate(HORNS, 1):
        body = json.dumps({"text": prompt, "duration_seconds": 1.2, "prompt_influence": 0.6}).encode()
        req = urllib.request.Request(API + "/v1/sound-generation", data=body, method="POST",
                                     headers={"xi-api-key": key, "Content-Type": "application/json", "Accept": "audio/mpeg"})
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                data = r.read()
        except urllib.error.HTTPError as e:
            sys.exit(f"ElevenLabs said no ({e.code}): {e.read().decode(errors='replace')[:300]}")
        path = os.path.join(OUT, "samples", f"horn_{n}.mp3")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        open(path, "wb").write(data)
        print(f"Horn number {n}")
        play(path)
        subprocess.run(["sleep", "1"])
    print("\nPick one with:  python3 make-voices.py --pick-horn NUMBER")


def embed():
    import base64
    html = open(GAME, encoding="utf-8").read()
    clips = {}
    for cid, who, text in lines():
        path = os.path.join(OUT, cid + ".mp3")
        if os.path.exists(path):
            clips[cid] = base64.b64encode(open(path, "rb").read()).decode()
    horn = os.path.join(OUT, "sfx_horn.mp3")
    if os.path.exists(horn):
        clips["sfx_horn"] = base64.b64encode(open(horn, "rb").read()).decode()
    new, n = re.subn(r"/\*CLIPS_START\*/.*?/\*CLIPS_END\*/",
                     lambda m: "/*CLIPS_START*/" + json.dumps(clips) + "/*CLIPS_END*/", html, flags=re.S)
    if not n:
        sys.exit("Couldn't find the clip spot in wilders-wild-ride.html")
    open(GAME, "w", encoding="utf-8").write(new)
    print(f"Built {len(clips)} voice clips into wilders-wild-ride.html ({len(new) // 1048576} MB).")


def main():
    ap = argparse.ArgumentParser(description="Make real voices for Wilder's Wild Ride")
    ap.add_argument("--gal", help="ElevenLabs voice ID for the southern gal")
    ap.add_argument("--santa", help="ElevenLabs voice ID for Santa")
    ap.add_argument("--guy", help="ElevenLabs voice ID for the southern guy")
    ap.add_argument("--all", action="store_true", help="make every line (after you approve the samples)")
    ap.add_argument("--list", action="store_true", help="print every line and file name")
    ap.add_argument("--horn", action="store_true", help="make 3 real horn sounds to choose from")
    ap.add_argument("--pick-horn", type=int, help="use this horn number in the game")
    ap.add_argument("--embed", action="store_true", help="build the clips into the game file")
    ap.add_argument("--find", choices=["santa", "gal"], help="list voices to try and play their previews")
    ap.add_argument("--count", type=int, default=5, help="how many voices --find shows (default 5)")
    a = ap.parse_args()

    if a.pick_horn:
        import shutil
        src = os.path.join(OUT, "samples", f"horn_{a.pick_horn}.mp3")
        if not os.path.exists(src):
            sys.exit("Make the horns first with --horn")
        shutil.copy(src, os.path.join(OUT, "sfx_horn.mp3"))
        print(f"Horn number {a.pick_horn} it is!")
        embed()
        return
    if a.embed:
        embed()
        return
    if a.list:
        for cid, who, text in lines():
            print(f"{cid}.mp3\t{text}")
        return

    key = get_key()
    if a.horn:
        make_horns(key)
        return
    if a.find:
        find(key, a.find, a.count)
        return
    ids = {"helper": a.gal, "santa": a.santa, "guy": a.guy}
    if not (a.gal or a.santa or a.guy):
        sys.exit("Give at least one voice:  --gal, --guy and/or --santa VOICE_ID")

    if not a.all:
        for who, vid in ids.items():
            if not vid:
                continue
            name = {"helper": "Southern gal", "guy": "Southern guy", "santa": "Santa"}[who]
            path = os.path.join(OUT, "samples", f"{who}_sample.mp3")
            print(f"Making a {name} sample...")
            speak(key, vid, who, SAMPLES[who], path)
            print(f"   Playing {path}")
            play(path)
        print("\nLike them? Run the same command again with --all to make every line.")
        print("Not quite right? Try a different voice ID and run this again.")
        return

    todo = [(c, w, t) for c, w, t in lines() if ids.get(w)]
    made = 0
    for n, (cid, who, text) in enumerate(todo, 1):
        path = os.path.join(OUT, cid + ".mp3")
        if os.path.exists(path):
            continue
        print(f"[{n}/{len(todo)}] {cid}: {text}")
        speak(key, ids[who], who, text, path)
        made += 1
    print(f"\nDone! Made {made} new clip(s) in {OUT}")
    embed()
    print("Keep the voices folder next to wilders-wild-ride.html, or in the game go to")
    print("Settings > Voice Clips > Import Many and pick all the files.")


if __name__ == "__main__":
    main()
