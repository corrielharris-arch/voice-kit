#!/usr/bin/env python3
"""Make the recorded voice for the Book Explorers Phonics Games with Microsoft Azure text to speech.

Run once on your own computer. It reads lines.json (every line the games say), asks Azure to speak each
line, and saves the audio in the games' voice folder. Your Azure key stays on your computer; it is never
put into the games.

    python3 make_voice.py --key YOUR_KEY --region eastus

Optional:
    --voice en-US-JennyNeural   any Azure voice name
    --style cheerful            cheerful, friendly, or none
    --out ../book-explorers-games/voice
    --fast                      for a paid Standard (S0) resource: no free-tier pause between lines
    --test                      make only the first 10 lines, to hear the voice before making them all

It can be stopped and started again: lines already made are skipped. Uses only the Python standard library.
"""
import argparse, json, os, sys, time, urllib.request, urllib.error
from xml.sax.saxutils import escape

HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--key', default=os.environ.get('AZURE_SPEECH_KEY'), help='Azure Speech key (or set AZURE_SPEECH_KEY)')
ap.add_argument('--region', default=os.environ.get('AZURE_SPEECH_REGION', 'eastus'), help='Azure region, such as eastus')
ap.add_argument('--voice', default='en-US-JennyNeural')
ap.add_argument('--style', default='cheerful', help='cheerful, friendly, or none')
ap.add_argument('--rate', default='-8%', help='speaking rate, such as -8%% (a little slower for young children)')
ap.add_argument('--lines', default=os.path.join(HERE, 'lines.json'))
ap.add_argument('--out', default=os.path.join(HERE, '..', 'book-explorers-games', 'voice'))
ap.add_argument('--fast', action='store_true', help='paid Standard (S0) resource: skip the free-tier pause')
ap.add_argument('--test', action='store_true', help='make only the first 10 lines')
ap.add_argument('--endpoint', help=argparse.SUPPRESS)
a = ap.parse_args()
if not a.key:
    sys.exit('Add your Azure Speech key: python3 make_voice.py --key YOUR_KEY --region YOUR_REGION')

lines = json.load(open(a.lines, encoding='utf-8'))
if a.test: lines = lines[:10]
os.makedirs(a.out, exist_ok=True)
url = a.endpoint or f'https://{a.region}.tts.speech.microsoft.com/cognitiveservices/v1'
headers = {'Ocp-Apim-Subscription-Key': a.key, 'Content-Type': 'application/ssml+xml',
           'X-Microsoft-OutputFormat': 'audio-24khz-48kbitrate-mono-mp3', 'User-Agent': 'book-explorers-voice'}
pause = 0 if a.fast else 3.2          # the free tier allows 20 requests a minute

def ssml(x):
    # A line may give 'ipa' to fix how a lone word is said, e.g. the word "the" said as "thuh", not "thee".
    # 'say' (optional) is the word inside the phoneme tag when the line's text is only a label, such as "read, said like red".
    say = f"<phoneme alphabet='ipa' ph='{escape(x['ipa'])}'>{escape(x.get('say', x['text']))}</phoneme>" if x.get('ipa') else escape(x['text'])
    body = f"<prosody rate='{a.rate}'>{say}</prosody>"
    if a.style and a.style != 'none':
        body = f"<mstts:express-as style='{a.style}'>{body}</mstts:express-as>"
    return (f"<speak version='1.0' xmlns='http://www.w3.org/2001/10/synthesis' xmlns:mstts='https://www.w3.org/2001/mstts' "
            f"xml:lang='en-US'><voice name='{a.voice}'>{body}</voice></speak>").encode('utf-8')

todo = [x for x in lines if not os.path.exists(os.path.join(a.out, x['key'] + '.mp3'))]
mins = len(todo) * (pause + 0.6) / 60
print(f'{len(lines)} lines, {len(lines) - len(todo)} already made, {len(todo)} to make (about {mins:.0f} minutes).')
print(f'Voice: {a.voice}, style: {a.style}. Press Ctrl+C to stop; run again later to continue.\n')

made = 0; failed = []
for n, x in enumerate(todo, 1):
    path = os.path.join(a.out, x['key'] + '.mp3')
    for attempt in range(5):
        try:
            req = urllib.request.Request(url, data=ssml(x), headers=headers, method='POST')
            with urllib.request.urlopen(req, timeout=30) as r: audio = r.read()
            if len(audio) < 200: raise ValueError('empty audio')
            open(path + '.part', 'wb').write(audio); os.replace(path + '.part', path); made += 1
            break
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                sys.exit(f'\nAzure refused the key (error {e.code}). Check the key and that --region matches your Speech resource.')
            if e.code == 400:
                sys.exit(f'\nAzure did not accept the voice or style (error 400). Check --voice "{a.voice}" and --style "{a.style}".')
            wait = 15 * (attempt + 1) if e.code == 429 else 5
            print(f'  busy (error {e.code}); waiting {wait} seconds…'); time.sleep(wait)
        except Exception as e:
            print(f'  network problem ({e}); trying again…'); time.sleep(5)
    else:
        failed.append(x['text'])
    if n % 25 == 0 or n == len(todo): print(f'{n} of {len(todo)} done')
    time.sleep(pause)

# index.json tells the games which clips exist
keys = sorted(f[:-4] for f in os.listdir(a.out) if f.endswith('.mp3'))
name = a.voice.split('-')[-1].replace('Neural', '')
json.dump(dict(voice=a.voice, style=a.style, name=name, keys=keys), open(os.path.join(a.out, 'index.json'), 'w'))
print(f'\nMade {made} clips. {len(keys)} clips are in {os.path.abspath(a.out)}.')
if failed: print(f'{len(failed)} lines did not work; run the script again to retry them.')
print('Upload the whole voice folder to your website, next to index.html.')
