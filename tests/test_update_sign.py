"""Signed updates: the computer app only installs an update signed with Sevbify's release key."""
import hashlib
import io
import json
import os
import zipfile

import pytest

from core import app_update, update_sign


@pytest.fixture
def test_key(monkeypatch):
    from Cryptodome.PublicKey import ECC
    seed = os.urandom(32).hex()
    monkeypatch.setattr(update_sign, "PUBLIC_KEY_HEX", update_sign.public_from_seed(seed))
    return seed


def _zip():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("Sevbify/Sevbify.exe", b"app")
        z.writestr("Sevbify/_internal/x.txt", b"x")
    return buf.getvalue()


class Resp(io.BytesIO):
    headers = {}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


URL = "https://github.com/Obamna1234/Sevbify/releases/download/v9.9.9/Sevbify-Windows.zip"
SIG = "https://github.com/Obamna1234/Sevbify/releases/download/v9.9.9/Sevbify-update-signatures.json"


def _web(files):
    def opener(url):
        if url not in files:
            raise OSError("404")
        return Resp(files[url])
    return opener


def _sigs(seed, tag, name, data):
    sha = hashlib.sha256(data).hexdigest()
    return json.dumps({"tag": tag, "files": {name: {"sha256": sha, "signature": update_sign.sign(seed, tag, name, sha)}}}).encode()


def test_a_signed_update_installs(tmp_path, test_key):
    data = _zip()
    got = app_update.prepare(URL, str(tmp_path), opener=_web({URL: data, SIG: _sigs(test_key, "v9.9.9", "Sevbify-Windows.zip", data)}))
    assert os.path.isfile(os.path.join(got, "Sevbify.exe"))


@pytest.mark.parametrize("case", ["missing", "other_key", "swapped_file", "other_tag", "garbage"])
def test_anything_unsigned_is_refused(tmp_path, test_key, case):
    data = _zip()
    sigs = _sigs(test_key, "v9.9.9", "Sevbify-Windows.zip", data)
    files = {URL: data, SIG: sigs}
    if case == "missing":
        del files[SIG]
    elif case == "other_key":
        files[SIG] = _sigs(os.urandom(32).hex(), "v9.9.9", "Sevbify-Windows.zip", data)
    elif case == "swapped_file":
        files[URL] = _zip() + b"evil"
    elif case == "other_tag":
        files[SIG] = _sigs(test_key, "v1.0.0", "Sevbify-Windows.zip", data)
    else:
        files[SIG] = b"{not json" * 10
    with pytest.raises(app_update.UpdateError):
        app_update.prepare(URL, str(tmp_path), opener=_web(files))
    assert not os.path.exists(os.path.join(str(tmp_path), "update", "new"))       # nothing unpacked


def test_the_app_key_is_a_real_public_key():
    assert len(bytes.fromhex(update_sign.PUBLIC_KEY_HEX)) == 32
    update_sign._verifier()                                                    # loads


def test_installers_are_never_picked_by_the_updater(monkeypatch):
    from core import updates

    class Net:
        def get_json(self, *a, **k):
            return [{"tag_name": "v9.9.9", "prerelease": True, "assets": [
                {"name": "Sevbify-Windows-Setup.exe", "browser_download_url": "https://x/setup.exe"},
                {"name": "Sevbify-Mac.dmg", "browser_download_url": "https://x/mac.dmg"},
                {"name": "Sevbify-Windows.zip", "browser_download_url": "https://x/win.zip"},
                {"name": "Sevbify-macOS.zip", "browser_download_url": "https://x/mac.zip"}]}]
    assert updates.check_app(Net(), current="5.0.0-beta.1", plat="windows")["url"] == "https://x/win.zip"
    assert updates.check_app(Net(), current="5.0.0-beta.1", plat="macos")["url"] == "https://x/mac.zip"


def test_phones_and_32_bit_car_head_units_each_get_their_own_apk():
    from core import updates

    class Net:
        def get_json(self, *a, **k):
            return [{"tag_name": "v9.9.9", "prerelease": True, "assets": [
                {"name": "Sevbify-CarStereo-32bit.apk", "browser_download_url": "https://x/a32.apk"},
                {"name": "Sevbify-Android.apk", "browser_download_url": "https://x/a.apk"},
                {"name": "Sevbify-iOS.ipa", "browser_download_url": "https://x/i.ipa"}]}]
    assert updates.check_app(Net(), current="5.0.0-beta.1", plat="android")["url"] == "https://x/a.apk"
    assert updates.check_app(Net(), current="5.0.0-beta.1", plat="android32")["url"] == "https://x/a32.apk"
    assert updates.check_app(Net(), current="5.0.0-beta.1", plat="ios")["url"] == "https://x/i.ipa"


def test_phones_still_on_beta_51_or_older_are_offered_the_usual_apk_not_the_32_bit_one():
    """beta.51 and older take the first .apk of a release, and GitHub lists a release's files by name. So the 32-bit
    app's name must sort after Sevbify-Android.apk, or every phone updating from an old version gets the 32-bit app."""
    from core import sevby_engine
    names = sorted(["Sevbify-Android.apk", "Sevbify-CarStereo-32bit.apk", "Sevbify-iOS.ipa", "Sevbify-Linux.tar.gz",
                    "Sevbify-Mac.dmg", "Sevbify-macOS.zip", "Sevbify-update-signatures.json",
                    "Sevbify-Windows-Setup.exe", "Sevbify-Windows.zip"])
    rel = [{"tag_name": "v9.9.9", "prerelease": True, "html_url": "https://x",
            "assets": [{"name": n, "browser_download_url": "https://x/" + n} for n in names]}]
    assert sevby_engine.app_pick_release(rel, include_pre=True, plat="android")["url"].endswith("/Sevbify-Android.apk")
    for plat in ("windows", "linux", "ios"):
        assert not sevby_engine.app_pick_release(rel, include_pre=True, plat=plat)["url"].endswith(".apk")


# --- 25 Dec 2026 (security audit): the phones check the same signature, without a crypto library ----------------
RFC8032 = [   # RFC 8032, section 7.1: public key, message, signature
    ("d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a", "",
     "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b"),
    ("3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c", "72",
     "92a009a9f0d4cab8720e820b5f642540a2b27b5416503f8fb3762223ebdb69da085ac1e43e15996e458f3613d0f11d8c387b2eaeb4302aeeb00d291612bb0c00"),
    ("fc51cd8e6218a1a38da47ed00230f0580816ed13ba3303ac5deb911548908025", "af82",
     "6291d657deec24024827e69c3abe01a30ce548a284743a445e3680d7db5ac3ac18ff9b538d16f290ae67f760984dc6594a7c15e9716ed28dc027beceea1ec40a"),
]


@pytest.mark.parametrize("public,msg,sig", RFC8032)
def test_the_plain_python_check_passes_the_standard_examples_and_refuses_anything_changed(public, msg, sig):
    v = update_sign._verifier(public, pure=True)
    msg, sig = bytes.fromhex(msg), bytes.fromhex(sig)
    v.verify(msg, sig)                                           # no error = accepted
    for i in range(64):
        bad = bytearray(sig)
        bad[i] ^= 1
        with pytest.raises(ValueError):
            v.verify(msg, bytes(bad))
    with pytest.raises(ValueError):
        v.verify(msg + b"x", sig)
    with pytest.raises(ValueError):
        v.verify(msg, sig[:63])
    other = RFC8032[0][0] if public != RFC8032[0][0] else RFC8032[1][0]
    with pytest.raises(ValueError):
        update_sign._verifier(other, pure=True).verify(msg, sig)


def test_the_plain_python_check_and_the_library_agree(test_key):
    sha = hashlib.sha256(b"an apk").hexdigest()
    good = update_sign.sign(test_key, "v9.9.9", "Sevbify-Android.apk", sha)
    import base64
    raw = base64.b64decode(good)
    for pure in (True, False):
        v = update_sign._verifier(pure=pure)
        v.verify(update_sign.message("v9.9.9", "Sevbify-Android.apk", sha), raw)
        for wrong in (update_sign.message("v9.9.8", "Sevbify-Android.apk", sha),
                      update_sign.message("v9.9.9", "Sevbify-CarStereo-32bit.apk", sha),
                      update_sign.message("v9.9.9", "Sevbify-Android.apk", "0" * 64)):
            with pytest.raises(ValueError):
                v.verify(wrong, raw)


def test_sevbifys_real_key_is_usable_by_the_plain_python_check():
    update_sign._verifier(pure=True)                              # the pinned key is a valid point
    with pytest.raises(ValueError):
        update_sign._verifier(pure=True).verify(b"x", b"\x00" * 64)


def test_a_phone_update_must_be_signed_for_that_release_that_file_and_those_exact_bytes(test_key, monkeypatch):
    apk_url = "https://github.com/Obamna1234/Sevbify/releases/download/v9.9.9/Sevbify-Android.apk"
    sha = hashlib.sha256(b"the apk").hexdigest()
    signed = json.dumps({"tag": "v9.9.9", "files": {"Sevbify-Android.apk": {
        "sha256": sha, "signature": update_sign.sign(test_key, "v9.9.9", "Sevbify-Android.apk", sha)}}}).encode()
    asked = []

    def fetch(url):
        asked.append(url)
        return signed
    real = update_sign._verifier
    for pure in (True, False):                                    # the phone's way and the computer's way
        monkeypatch.setattr(update_sign, "_verifier", lambda public_hex=None, _p=pure: real(public_hex, pure=_p))
        assert update_sign.check_download(apk_url, sha, fetch) == "v9.9.9"
        assert asked[-1] == SIG
        for url, digest, served in (
                (apk_url, hashlib.sha256(b"another apk").hexdigest(), signed),             # other bytes
                (apk_url.replace("Android", "CarStereo-32bit"), sha, signed),               # another file
                (apk_url.replace("v9.9.9", "v9.9.8"), sha, signed),                         # another release
                (apk_url, sha, b""), (apk_url, sha, b"{}"), (apk_url, sha, b"x" * 70_000),  # no / empty / huge list
                (apk_url, sha, signed.replace(b"v9.9.9", b"v9.9.7"))):
            with pytest.raises(update_sign.SignatureError):
                update_sign.check_download(url, digest, lambda u: served)
        with pytest.raises(update_sign.SignatureError):
            update_sign.check_download("https://example.com/Sevbify-Android.apk", sha, fetch)

        def down(url):
            raise OSError("no connection")
        with pytest.raises(update_sign.SignatureError):
            update_sign.check_download(apk_url, sha, down)


def test_an_older_release_is_not_an_update():
    app_update.refuse_older("v9.9.9", current="5.0.0-beta.55")
    app_update.refuse_older("v5.0.0-beta.56", current="5.0.0-beta.55")
    app_update.refuse_older("v5.0.0", current="5.0.0-beta.55")
    for tag in ("v5.0.0-beta.55", "v5.0.0-beta.10", "v4.9.3", "5.0.0-beta.54"):
        with pytest.raises(app_update.UpdateError) as e:
            app_update.refuse_older(tag, current="5.0.0-beta.55")
        assert "isn't newer" in str(e.value)
    for tag in ("", "latest", "v9.9.9; rm -rf", "v9", "../v9.9.9", "v9.9.9-beta"):
        with pytest.raises(app_update.UpdateError):
            app_update.refuse_older(tag, current="5.0.0-beta.55")


def test_release_links_with_odd_characters_are_refused():
    """The signed words are tag, name and checksum on separate lines: a name or tag with a line break (or anything
    but plain letters, digits, dot, dash, underscore) is never accepted, so one can't be passed off as the other."""
    from core import update_sign
    base = "https://github.com/Obamna1234/Sevbify/releases/download/"
    assert update_sign.parse_release_url(base + "v5.0.0-beta.56/Sevbify-Android.apk")[1:] == ("v5.0.0-beta.56", "Sevbify-Android.apk")
    for bad in ("v1\na/b", "v1/a\nb", "v1/a b", "v1/a%0Ab", "v1/../x", "v1//x", "v 1/x", "v1/x?y", "v1/x#y"):
        with pytest.raises(update_sign.SignatureError):
            update_sign.parse_release_url(base + bad)


def test_the_computer_app_does_not_download_an_older_release(tmp_path):
    from core import app_update

    def opener(*a, **k):
        raise AssertionError("an older release must not even be downloaded")
    url = "https://github.com/Obamna1234/Sevbify/releases/download/v5.0.0-beta.48/Sevbify-Windows.zip"
    with pytest.raises(app_update.UpdateError, match="isn't newer"):
        app_update.prepare(url, str(tmp_path), opener=opener, current="5.0.0-beta.55")
    assert not (tmp_path / "update").exists()
