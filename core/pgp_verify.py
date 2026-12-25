"""Checking a detached OpenPGP signature without any extra library: just enough of the format (RFC 4880) to check
the RSA signature yt-dlp publishes over its checksum list (SHA2-256SUMS.sig). Nothing here can sign.

Why: Sevbify can download a newer yt-dlp when YouTube stops working. Its checksum comes from the same download page
as the file, which only proves the download isn't damaged. The signature proves the checksum list was made by the
holder of yt-dlp's signing key, so a tampered release page is refused.

Only what is needed is accepted: a version 4 signature over a binary document, made with RSA and SHA-256 or SHA-512,
by the one key pinned below. Anything else is "not verified"."""
import base64
import hashlib
import hmac

# yt-dlp's release signing key (https://github.com/yt-dlp/yt-dlp/blob/master/public.key), pinned by its fingerprint.
YTDLP_FINGERPRINT = "AC0CBBE6848D6A873464AF4E57CF65933B5A7581"
YTDLP_PUBLIC_KEY = """\
-----BEGIN PGP PUBLIC KEY BLOCK-----

mQINBGP78C4BEAD0rF9zjGPAt0thlt5C1ebzccAVX7Nb1v+eqQjk+WEZdTETVCg3
WAM5ngArlHdm/fZqzUgO+pAYrB60GKeg7ffUDf+S0XFKEZdeRLYeAaqqKhSibVal
DjvOBOztu3W607HLETQAqA7wTPuIt2WqmpL60NIcyr27LxqmgdN3mNvZ2iLO+bP0
nKR/C+PgE9H4ytywDa12zMx6PmZCnVOOOu6XZEFmdUxxdQ9fFDqd9LcBKY2LDOcS
Yo1saY0YWiZWHtzVoZu1kOzjnS5Fjq/yBHJLImDH7pNxHm7s/PnaurpmQFtDFruk
t+2lhDnpKUmGr/I/3IHqH/X+9nPoS4uiqQ5HpblB8BK+4WfpaiEg75LnvuOPfZIP
KYyXa/0A7QojMwgOrD88ozT+VCkKkkJ+ijXZ7gHNjmcBaUdKK7fDIEOYI63Lyc6Q
WkGQTigFffSUXWHDCO9aXNhP3ejqFWgGMtCUsrbkcJkWuWY7q5ARy/05HbSM3K4D
U9eqtnxmiV1WQ8nXuI9JgJQRvh5PTkny5LtxqzcmqvWO9TjHBbrs14BPEO9fcXxK
L/CFBbzXDSvvAgArdqqlMoncQ/yicTlfL6qzJ8EKFiqW14QMTdAn6SuuZTodXCTi
InwoT7WjjuFPKKdvfH1GP4bnqdzTnzLxCSDIEtfyfPsIX+9GI7Jkk/zZjQARAQAB
tDdTaW1vbiBTYXdpY2tpICh5dC1kbHAgc2lnbmluZyBrZXkpIDxjb250YWN0QGdy
dWI0ay54eXo+iQJOBBMBCgA4FiEErAy75oSNaoc0ZK9OV89lkztadYEFAmP78C4C
GwMFCwkIBwIGFQoJCAsCBBYCAwECHgECF4AACgkQV89lkztadYEVqQ//cW7TxhXg
7Xbh2EZQzXml0egn6j8QaV9KzGragMiShrlvTO2zXfLXqyizrFP4AspgjSn/4NrI
8mluom+Yi+qr7DXT4BjQqIM9y3AjwZPdywe912Lxcw52NNoPZCm24I9T7ySc8lmR
FQvZC0w4H/VTNj/2lgJ1dwMflpwvNRiWa5YzcFGlCUeDIPskLx9++AJE+xwU3LYm
jQQsPBqpHHiTBEJzMLl+rfd9Fg4N+QNzpFkTDW3EPerLuvJniSBBwZthqxeAtw4M
UiAXh6JvCc2hJkKCoygRfM281MeolvmsGNyQm+axlB0vyldiPP6BnaRgZlx+l6MU
cPqgHblb7RW5j9lfr6OYL7SceBIHNv0CFrt1OnkGo/tVMwcs8LH3Ae4a7UJlIceL
V54aRxSsZU7w4iX+PB79BWkEsQzwKrUuJVOeL4UDwWajp75OFaUqbS/slDDVXvK5
OIeuth3mA/adjdvgjPxhRQjA3l69rRWIJDrqBSHldmRsnX6cvXTDy8wSXZgy51lP
m4IVLHnCy9m4SaGGoAsfTZS0cC9FgjUIyTyrq9M67wOMpUxnuB0aRZgJE1DsI23E
qdvcSNVlO+39xM/KPWUEh6b83wMn88QeW+DCVGWACQq5N3YdPnAJa50617fGbY6I
gXIoRHXkDqe23PZ/jURYCv0sjVtjPoVC+bg=
=bJkn
-----END PGP PUBLIC KEY BLOCK-----
"""

_HASHES = {8: ("sha256", bytes.fromhex("3031300d060960864801650304020105000420")),
           10: ("sha512", bytes.fromhex("3051300d060960864801650304020305000440"))}


class NotVerified(Exception):
    pass


def _dearmor(text):
    """The bytes inside an ASCII-armoured block (or the bytes themselves if they aren't armoured)."""
    if isinstance(text, bytes):
        if not text.lstrip().startswith(b"-----BEGIN PGP"):
            return text
        text = text.decode("ascii", "replace")
    lines, body, started = text.strip().splitlines(), [], False
    for line in lines:
        line = line.strip()
        if line.startswith("-----BEGIN PGP"):
            started = True
            continue
        if line.startswith("-----END PGP"):
            break
        if not started or ":" in line:          # armour headers ("Version: ...")
            continue
        if line.startswith("="):                # the armour checksum
            break
        body.append(line)
    try:
        return base64.b64decode("".join(body), validate=True)
    except Exception:
        raise NotVerified("the key or signature isn't readable")


def _packets(data):
    """(tag, body, header) for each packet. Partial-length packets are not accepted (keys and signatures never use them)."""
    i, n = 0, len(data)
    while i < n:
        first = data[i]
        if not first & 0x80:
            raise NotVerified("damaged data")
        start = i
        if first & 0x40:                                    # new format
            tag = first & 0x3F
            if i + 1 >= n:
                raise NotVerified("damaged data")
            b = data[i + 1]
            if b < 192:
                length, i = b, i + 2
            elif b < 224:
                if i + 2 >= n:
                    raise NotVerified("damaged data")
                length, i = ((b - 192) << 8) + data[i + 2] + 192, i + 3
            elif b == 255:
                if i + 5 >= n:
                    raise NotVerified("damaged data")
                length, i = int.from_bytes(data[i + 2:i + 6], "big"), i + 6
            else:
                raise NotVerified("damaged data")
        else:                                               # old format
            tag, kind = (first >> 2) & 0x0F, first & 3
            if kind == 3:
                raise NotVerified("damaged data")
            size = (1, 2, 4)[kind]
            if i + 1 + size > n:
                raise NotVerified("damaged data")
            length, i = int.from_bytes(data[i + 1:i + 1 + size], "big"), i + 1 + size
        if length > 1_000_000 or i + length > n:
            raise NotVerified("damaged data")
        yield tag, data[i:i + length], data[start:i]
        i += length


def _mpi(body, at):
    if at + 2 > len(body):
        raise NotVerified("damaged data")
    bits = int.from_bytes(body[at:at + 2], "big")
    size = (bits + 7) // 8
    if bits > 16384 or at + 2 + size > len(body):
        raise NotVerified("damaged data")
    return int.from_bytes(body[at + 2:at + 2 + size], "big"), at + 2 + size


def rsa_keys(key_text):
    """{fingerprint: (n, e)} for every version-4 RSA key (primary or subkey) in a public key block."""
    out = {}
    for tag, body, _ in _packets(_dearmor(key_text)):
        if tag not in (6, 14) or len(body) < 6 or body[0] != 4 or body[5] not in (1, 3):
            continue
        n, at = _mpi(body, 6)
        e, _ = _mpi(body, at)
        fingerprint = hashlib.sha1(b"\x99" + len(body).to_bytes(2, "big") + body).hexdigest().upper()
        out[fingerprint] = (n, e)
    return out


def verify(data, signature, key_text=YTDLP_PUBLIC_KEY, fingerprint=YTDLP_FINGERPRINT):
    """True only if `signature` (a detached OpenPGP signature, armoured or not) is a valid signature over the bytes
    `data` by the pinned key. Never raises: anything unexpected is simply not verified."""
    try:
        return _verify(bytes(data), signature, key_text, fingerprint.replace(" ", "").upper())
    except NotVerified:
        return False
    except Exception:
        return False


def _verify(data, signature, key_text, fingerprint):
    key = rsa_keys(key_text).get(fingerprint)
    if key is None:
        raise NotVerified("the pinned key isn't in the key block")
    n, e = key
    if n.bit_length() < 2048 or e < 3 or e % 2 == 0:
        raise NotVerified("weak key")
    sig = next((body for tag, body, _ in _packets(_dearmor(signature)) if tag == 2), None)
    if sig is None or len(sig) < 10 or sig[0] != 4:
        raise NotVerified("not a version 4 signature")
    sig_class, pub_algo, hash_algo = sig[1], sig[2], sig[3]
    if sig_class != 0x00 or pub_algo not in (1, 3) or hash_algo not in _HASHES:
        raise NotVerified("not an RSA signature over a file with SHA-256 or SHA-512")
    hashed_len = int.from_bytes(sig[4:6], "big")
    end_hashed = 6 + hashed_len
    if end_hashed + 2 > len(sig):
        raise NotVerified("damaged signature")
    unhashed_len = int.from_bytes(sig[end_hashed:end_hashed + 2], "big")
    at = end_hashed + 2 + unhashed_len
    if at + 2 > len(sig):
        raise NotVerified("damaged signature")
    left16 = sig[at:at + 2]
    s, _ = _mpi(sig, at + 2)
    name, prefix = _HASHES[hash_algo]
    h = hashlib.new(name)
    h.update(data)
    h.update(sig[:end_hashed])
    h.update(b"\x04\xff" + end_hashed.to_bytes(4, "big"))
    digest = h.digest()
    if digest[:2] != left16:
        raise NotVerified("the signature is for other data")
    if s >= n:
        raise NotVerified("damaged signature")
    k = (n.bit_length() + 7) // 8
    tail = prefix + digest
    if k < len(tail) + 11:
        raise NotVerified("key too small")
    expected = b"\x00\x01" + b"\xff" * (k - len(tail) - 3) + b"\x00" + tail      # EMSA-PKCS1-v1_5, compared whole
    got = pow(s, e, n).to_bytes(k, "big")
    if not hmac.compare_digest(got, expected):
        raise NotVerified("the signature doesn't match")
    return True
