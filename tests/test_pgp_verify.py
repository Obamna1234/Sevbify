"""The yt-dlp fix is only installed when yt-dlp's checksum list is signed with yt-dlp's own key (core/pgp_verify.py).
The fixtures: a real yt-dlp checksum list with its real signature (public files), and signatures made with a
throwaway key that exists only for these tests."""
import os

import pytest

from core import pgp_verify as P
from core import updates

HERE = os.path.join(os.path.dirname(__file__), "fixtures", "pgp")


def read(name):
    with open(os.path.join(HERE, name), "rb") as f:
        return f.read()


SUMS, SIG = read("ytdlp-SHA2-256SUMS"), read("ytdlp-SHA2-256SUMS.sig")
TEST_KEY, TEST_FP, DATA = read("test.key").decode(), read("test.fingerprint").decode().strip(), read("data.txt")


def test_the_pinned_key_is_the_one_in_the_code():
    assert list(P.rsa_keys(P.YTDLP_PUBLIC_KEY)) == [P.YTDLP_FINGERPRINT]
    n, e = P.rsa_keys(P.YTDLP_PUBLIC_KEY)[P.YTDLP_FINGERPRINT]
    assert n.bit_length() == 4096 and e == 65537


def test_yt_dlps_real_signature_over_its_real_checksum_list_is_accepted():
    assert P.verify(SUMS, SIG) is True


@pytest.mark.parametrize("change", ["one byte more", "one digit", "one bit in the signature", "cut signature",
                                    "no signature", "rubbish", "other key's signature"])
def test_anything_else_is_refused(change):
    data, sig = SUMS, SIG
    if change == "one byte more":
        data = SUMS + b"\n"
    elif change == "one digit":
        data = SUMS.replace(b"6", b"7", 1)
    elif change == "one bit in the signature":
        b = bytearray(SIG)
        b[-9] ^= 1
        sig = bytes(b)
    elif change == "cut signature":
        sig = SIG[:200]
    elif change == "no signature":
        sig = b""
    elif change == "rubbish":
        sig = bytes(range(256)) * 3
    else:
        data, sig = DATA, read("s256.sig")            # a perfectly good signature, but not by yt-dlp's key
    assert P.verify(data, sig) is False


def test_another_key_cannot_stand_in_and_only_plain_file_signatures_count():
    assert P.verify(DATA, read("s256.sig"), TEST_KEY, TEST_FP) is True            # SHA-256, binary
    assert P.verify(DATA, read("s512.asc"), TEST_KEY, TEST_FP) is True            # SHA-512, armoured
    assert P.verify(DATA, read("s512.asc").decode(), TEST_KEY, TEST_FP) is True   # given as text
    assert P.verify(DATA + b"x", read("s256.sig"), TEST_KEY, TEST_FP) is False
    assert P.verify(DATA, read("s1.sig"), TEST_KEY, TEST_FP) is False             # SHA-1: too weak, refused
    assert P.verify(DATA, read("text.sig"), TEST_KEY, TEST_FP) is False           # a "text" signature: not what yt-dlp makes
    assert P.verify(DATA, read("s256.sig"), TEST_KEY, P.YTDLP_FINGERPRINT) is False   # right block, wrong pinned key
    assert P.verify(SUMS, SIG, TEST_KEY, TEST_FP) is False                        # yt-dlp's signature, another key
    assert P.verify(DATA, read("s256.sig"), "not a key", TEST_FP) is False
    assert P.verify(DATA, read("s256.sig"), TEST_KEY, "") is False


def test_damaged_input_never_raises():
    for sig in (b"\x00", b"\xff" * 10, b"\x89", b"\x89\x02", b"\x89\xff\xff" + b"\x00" * 50, b"\xc2\xff\xff\xff\xff\xff",
                b"-----BEGIN PGP SIGNATURE-----\n\n!!!!\n-----END PGP SIGNATURE-----", SIG[:6], SIG[:-1], SIG + b"\x00"):
        assert P.verify(SUMS, sig) in (True, False)
    # Every byte flipped in turn: never an error, and never accepted, except inside the one part of an OpenPGP
    # signature that is not signed by design (the "unhashed" notes, here the key's short id, which is not used).
    body = SIG[3:]                                     # after the 3-byte packet header
    hashed = int.from_bytes(body[4:6], "big")
    unhashed = int.from_bytes(body[6 + hashed:8 + hashed], "big")
    free = range(3 + 8 + hashed, 3 + 8 + hashed + unhashed)
    for i in range(len(SIG)):
        b = bytearray(SIG)
        b[i] ^= 0x55
        got = P.verify(SUMS, bytes(b))
        assert got is False or (got is True and i in free), i


def test_the_fix_is_not_installed_without_yt_dlps_signature(tmp_path):
    tmp_path = tmp_path / "fix"                          # its own folder: the app's test data folder is tmp_path itself
    tmp_path.mkdir()
    served = {"SHA2-256SUMS": SUMS, "SHA2-256SUMS.sig": SIG, "yt-dlp": b"not the real program"}
    asked = []

    def fetch(url):
        asked.append(url.rsplit("/", 1)[1])
        return served[url.rsplit("/", 1)[1]]
    ok, msg = updates.download_verified_ytdlp("2026.12.13", fetch=fetch, dest_dir=str(tmp_path))
    assert not ok and "didn't match its official checksum" in msg           # the signature passed; the file is wrong
    assert asked == ["SHA2-256SUMS", "SHA2-256SUMS.sig", "yt-dlp"]
    for name, blob in (("SHA2-256SUMS", SUMS.replace(b"6", b"7", 1)), ("SHA2-256SUMS.sig", b""), ("SHA2-256SUMS.sig", SIG[:99])):
        asked.clear()
        ok, msg = updates.download_verified_ytdlp("2026.12.13", fetch=lambda u: dict(served, **{name: blob})[u.rsplit("/", 1)[1]],
                                                  dest_dir=str(tmp_path))
        assert not ok and "isn't signed with yt-dlp's release key" in msg, name
    assert not os.listdir(tmp_path)                                         # nothing was written at any point

    def no_sig(url):
        if url.endswith(".sig"):
            raise OSError("404")
        return served[url.rsplit("/", 1)[1]]
    ok, msg = updates.download_verified_ytdlp("2026.12.13", fetch=no_sig, dest_dir=str(tmp_path))
    assert not ok and "isn't signed" in msg
