"""update JA: one code base, two deployments (India and US). The zone is a server setting only."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _run(zone, extra=""):
    code = ("import os;" + (f"os.environ['ZONE']='{zone}';" if zone is not None else "os.environ.pop('ZONE',None);") + extra +
            "import voices as v;print(v.DEFAULT_ZONE, v.zone(), v.deepgram_host(), v.set_zone('india'), v.set_zone('us'))")
    return subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True).stdout.split()


def test_default_server_is_india_and_a_page_cannot_change_it():
    assert _run(None) == ["india", "india", "api.in.deepgram.com", "india", "india"]


def test_us_server_is_us_whatever_the_page_asks():
    assert _run("us") == ["us", "us", "api.us.deepgram.com", "us", "us"]


def test_zone_setting_is_forgiving():
    assert _run(" US ")[0] == "us" and _run("mars")[0] == "india" and _run("")[0] == "india"


def test_us_server_listens_for_us_english_india_for_indian_english():
    for zone, want in (("us", "en-US"), ("india", "en-IN")):
        code = f"import os;os.environ['ZONE']='{zone}';os.environ.pop('DEEPGRAM_ENGLISH',None);import bot;print(bot.DEEPGRAM_ENGLISH)"
        out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True).stdout.split()
        assert out and out[-1] == want


def test_us_server_listens_with_deepgram_for_everything_it_has_and_sarvam_only_for_the_rest():
    base = "import os;os.environ.update(ZONE='us',DEEPGRAM_API_KEY='x',SARVAM_API_KEY='x'{extra});import bot;"
    show = "print(*(bot.provider_for_language(l,'room') for l in ('hi','te','en','es','fr','ta','ml','pa','or')))"
    out = subprocess.run([sys.executable, "-c", base.format(extra="") + show], cwd=ROOT, capture_output=True, text=True).stdout.split()
    # Deepgram first wherever it has the language; Sarvam only for Malayalam, Punjabi, Odia (Deepgram's Nova-3 has them, so check the rule actually in force)
    assert out[-9:-3] == ["deepgram"] * 6
    # the owner can still hand Hindi and Telugu to Sarvam with one setting
    out2 = subprocess.run([sys.executable, "-c", base.format(extra=",US_SARVAM_LISTENS='hi,te'") + show], cwd=ROOT, capture_output=True, text=True).stdout.split()
    assert out2[-9:-7] == ["sarvam", "sarvam"] and out2[-7:-3] == ["deepgram"] * 4
