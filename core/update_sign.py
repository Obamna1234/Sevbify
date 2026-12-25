"""Signed updates: the computer app only installs an update signed with Sevbify's own release key.

Each release has a small file, Sevbify-update-signatures.json, made by the release build with a secret key that
only exists as a GitHub secret (UPDATE_SIGNING_KEY) and in the owner's offline backup, never in this code. For each
download it holds an Ed25519 signature over the release's tag, the file's name and its SHA-256. Sevbify checks that
signature with the public key below before installing anything, so a file swapped on the release page (or a fake
release published from a stolen GitHub account) is refused.

Phones are protected already: Android only installs an update signed with the same app key, and the iPhone app is
installed through SideStore / AltStore.
"""
import base64
import json

# The public half of Sevbify's update key (safe to publish; it can only check signatures, not make them).
PUBLIC_KEY_HEX = "883c057e4f27718282450a065ac6df9799cf25b825e10412f48e5714b6fd20bd"
SIGNATURES_NAME = "Sevbify-update-signatures.json"
MAX_SIGNATURES_BYTES = 64 * 1024


class SignatureError(Exception):
    pass


def message(tag, name, sha256):
    return f"sevbify-update-v1\n{tag}\n{name}\n{sha256.lower()}".encode("utf-8")


class _PureVerifier:
    """Ed25519 signature check (RFC 8032) in plain Python, for the phones, whose build has no crypto library.
    Checking only (it can't sign), on public data only, so it needn't run in constant time. The same test vectors
    as the library pass (tests/test_update_sign.py)."""
    _P = 2 ** 255 - 19
    _L = 2 ** 252 + 27742317777372353535851937790883648493
    _D = -121665 * pow(121666, _P - 2, _P) % _P
    _I = pow(2, (_P - 1) // 4, _P)

    def __init__(self, public):
        if len(public) != 32:
            raise ValueError("bad key")
        self.public = bytes(public)

    @classmethod
    def _add(cls, a, b):
        p, d = cls._P, cls._D
        (x1, y1, z1, t1), (x2, y2, z2, t2) = a, b
        A, B = (y1 - x1) * (y2 - x2) % p, (y1 + x1) * (y2 + x2) % p
        C, D = t1 * 2 * d * t2 % p, z1 * 2 * z2 % p
        E, F, G, H = B - A, D - C, D + C, B + A
        return (E * F % p, G * H % p, F * G % p, E * H % p)

    @classmethod
    def _mul(cls, k, point):
        out = (0, 1, 1, 0)
        while k > 0:
            if k & 1:
                out = cls._add(out, point)
            point = cls._add(point, point)
            k >>= 1
        return out

    @classmethod
    def _point(cls, data):
        p = cls._P
        y = int.from_bytes(data, "little")
        sign, y = y >> 255, y & ((1 << 255) - 1)
        if y >= p:
            raise ValueError("bad point")
        x2 = (y * y - 1) * pow(cls._D * y * y + 1, p - 2, p) % p
        if x2 == 0:
            if sign:
                raise ValueError("bad point")
            x = 0
        else:
            x = pow(x2, (p + 3) // 8, p)
            if (x * x - x2) % p != 0:
                x = x * cls._I % p
            if (x * x - x2) % p != 0:
                raise ValueError("bad point")
            if (x & 1) != sign:
                x = p - x
        return (x, y, 1, x * y % p)

    @classmethod
    def _same(cls, a, b):
        p = cls._P
        return (a[0] * b[2] - b[0] * a[2]) % p == 0 and (a[1] * b[2] - b[1] * a[2]) % p == 0

    def verify(self, msg, signature):
        import hashlib
        if len(signature) != 64:
            raise ValueError("bad signature")
        A = self._point(self.public)
        R = self._point(signature[:32])
        s = int.from_bytes(signature[32:], "little")
        if s >= self._L:
            raise ValueError("bad signature")
        h = int.from_bytes(hashlib.sha512(signature[:32] + self.public + msg).digest(), "little") % self._L
        gy = 4 * pow(5, self._P - 2, self._P) % self._P
        base = self._point(gy.to_bytes(32, "little"))               # the base point (its x is even)
        if not self._same(self._mul(s, base), self._add(R, self._mul(h, A))):
            raise ValueError("bad signature")


def _verifier(public_hex=None, pure=None):
    """Something with .verify(message, signature) that raises unless the signature is right. The crypto library where
    the app has it (computers), plain Python where it doesn't (phones); `pure` forces one or the other (tests)."""
    key = bytes.fromhex(public_hex or PUBLIC_KEY_HEX)
    if pure is None:
        try:
            from Cryptodome.Signature import eddsa  # noqa: F401
            pure = False
        except ImportError:
            pure = True
    if pure:
        return _PureVerifier(key)
    from Cryptodome.Signature import eddsa
    return eddsa.new(eddsa.import_public_key(key), "rfc8032")


def sign(seed_hex, tag, name, sha256):
    """Used by the release build (tools/sign_release.py). seed_hex: the 32-byte private key as hex."""
    from Cryptodome.PublicKey import ECC
    from Cryptodome.Signature import eddsa
    key = ECC.construct(curve="Ed25519", seed=bytes.fromhex(seed_hex.strip()))
    return base64.b64encode(eddsa.new(key, "rfc8032").sign(message(tag, name, sha256))).decode("ascii")


def public_from_seed(seed_hex):
    from Cryptodome.PublicKey import ECC
    key = ECC.construct(curve="Ed25519", seed=bytes.fromhex(seed_hex.strip()))
    return key.public_key().export_key(format="raw").hex()


def check(signatures_text, tag, name, sha256, public_hex=None):
    """Raise SignatureError unless signatures_text signs (tag, name, sha256) with Sevbify's key."""
    if not signatures_text or len(signatures_text) > MAX_SIGNATURES_BYTES:
        raise SignatureError("This update has no valid signature, so it wasn't installed.")
    try:
        data = json.loads(signatures_text)
        entry = data["files"][name]
        if str(data.get("tag")) != tag or str(entry.get("sha256", "")).lower() != sha256.lower():
            raise ValueError("mismatch")
        _verifier(public_hex).verify(message(tag, name, sha256), base64.b64decode(entry["signature"], validate=True))
    except SignatureError:
        raise
    except Exception:
        raise SignatureError("This update isn't signed with Sevbify's release key, so it wasn't installed. "
                             "Download Sevbify from its official release page instead.")


def check_download(url, sha256, fetch):
    """For the phones: is the file at this release link, with this SHA-256, signed with Sevbify's release key?
    `fetch(url)` returns the bytes of a small file. Raises SignatureError (with words for the user) if not."""
    sig_url, tag, name = parse_release_url(url)
    try:
        signatures = bytes(fetch(sig_url))[:MAX_SIGNATURES_BYTES + 1].decode("utf-8", "replace")
    except Exception:
        signatures = ""
    check(signatures, tag, name, sha256)
    return tag


def parse_release_url(url):
    """(signatures URL, tag, file name) for a GitHub release download link, or raise SignatureError."""
    import re
    m = re.fullmatch(r"(https://github\.com/Obamna1234/Sevbify/releases/download/)([A-Za-z0-9._-]+)/([A-Za-z0-9._-]+)", url or "")
    if not m:
        raise SignatureError("That isn't a Sevbify release download, so it wasn't installed.")
    return m.group(1) + m.group(2) + "/" + SIGNATURES_NAME, m.group(2), m.group(3)
