# Working rules for this repo (Sevbify)

These apply to every Claude session that works in this repository.

## Security (non-negotiable)
- **Never** create or change a workflow, script or file that outputs, uploads, prints, encrypts-and-uploads, or "backs up" any
  secret (signing keys, keystore passwords, API keys, tokens) – not as an artifact, release asset, log line, issue, comment or
  commit, not even password-protected or "temporary". This repo is public: Actions artifacts and logs can be downloaded by
  anyone signed in to GitHub. (On 1 Nov 2026 a "key backup" workflow did exactly this in other repos; keys had to be replaced.)
- If the owner asks for a key or password back: say GitHub never shows saved secrets again, and that the only copies are the
  ones the owner keeps privately (password manager / USB). Do not extract them.
- Never commit keystores (`*.jks`, `*.keystore`, `*.p12`), `*.b64` key files, passwords or API keys.
- Signing and other release secrets live in the protected GitHub environment `release` (deployment branches: `main`;
  tags: `v*`) and are only given to builds of `main` and release tags – never to other branches or pull requests.
  Any job that needs them declares `environment: release`. Keep it so; never pass them with `secrets: inherit` to
  branch or PR builds.
- Never trigger on `pull_request_target`, and never run code from a pull request with secrets available.
- Every release gets an independent security review of what changed since the last release.

## Releases
- Tests and builds run on every push. Nothing is published without the owner's go-ahead.
- Publish only after every test has passed on that exact commit **and** the owner says "release it". Beta first.
- Ask the owner before any version bump.
- Delete temporary branches once they are merged into `main`.

## Sevbify specifics
- Secrets in the `release` environment: `SEVBIFY_NEWKEY_BASE64`, `SEVBIFY_NEWKEY_PASSWORD`, `SEVBIFY_NEWKEY_ALIAS`.
  `ANDROID_KEYSTORE_BASE64` / `ANDROID_KEYSTORE_PASSWORD` (the original key, still needed: every APK is signed with it and
  rotated to the new key with `android/sign-rotated.sh`; Android 8 only sees the original key) and `UPDATE_SIGNING_KEY`
  (Ed25519 update signing; v48+ check updates against it – never replace it) are repository secrets.
- Never remove the original key from the signing step: without it existing installs can't update.
- A release is made by changing `VERSION` on `main`; the e2e workflow publishes only after the PC, Android (incl. Android 8
  and the upgrade-from-last-release test) and build jobs all pass.
- App rules: no tracking, no ads, nothing sold; never sign in to anyone's Spotify; never write the owner's name, email or
  location anywhere; only CC/openly licensed music and no photos of real people in tests and demos; every feature on PC,
  Android and iPhone; no servers.
- Don't change the look unless the owner asks: the beta.51 look (beta.49 plus the owner's fixes) is the baseline. Before a
  release, photograph every screen and dialog, compare them with the last release, and show the owner the pictures.
