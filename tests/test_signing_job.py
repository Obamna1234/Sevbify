"""The Android signing keys are only ever handed to the small "Android signing" job, which runs no build code.
(Plain text checks: the tests have no YAML reader.)"""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEYS = ("ANDROID_KEYSTORE_BASE64", "ANDROID_KEYSTORE_PASSWORD", "SEVBIFY_NEWKEY_BASE64", "SEVBIFY_NEWKEY_PASSWORD",
        "SEVBIFY_NEWKEY_ALIAS")


def jobs(text):
    """{job id: its text} for a workflow file (jobs are the two-space-indented keys under 'jobs:')."""
    body = text.split("\njobs:\n", 1)[1]
    parts = re.split(r"(?m)^  ([A-Za-z0-9_-]+):\n", body)
    return dict(zip(parts[1::2], parts[2::2]))


def read(name):
    with open(os.path.join(ROOT, ".github", "workflows", name), encoding="utf-8") as f:
        return f.read()


def test_only_the_signing_job_is_given_the_android_keys():
    for name in os.listdir(os.path.join(ROOT, ".github", "workflows")):
        for job, text in jobs(read(name)).items():
            code = "\n".join(line for line in text.splitlines() if not line.strip().startswith("#"))
            used = [k for k in KEYS if f"secrets.{k}" in code]
            if used:
                assert (name, job) == ("build.yml", "android-sign"), f"{name} job {job} is given {used}"


def test_no_workflow_hands_out_every_secret_at_once():
    for name in os.listdir(os.path.join(ROOT, ".github", "workflows")):
        text = "\n".join(line for line in read(name).splitlines() if not line.strip().startswith("#"))
        squashed = "".join(text.lower().split())             # GitHub ignores capitals and spaces in these
        for way in ("secrets:inherit", "tojson(secrets", "secrets[", "secrets.*"):
            assert way not in squashed, f"{name} uses {way}"
        head = text.split("\njobs:\n", 1)[0]
        assert "secrets." not in head, f"{name} sets a secret for every job at once"


def test_the_signing_job_runs_no_build_code():
    sign = jobs(read("build.yml"))["android-sign"]
    code = "\n".join(line for line in sign.splitlines() if not line.strip().startswith("#"))
    assert "environment: release" in code and "refs/heads/main" in code and "schedule" in code
    uses = re.findall(r"uses: (\S+)", code)
    assert uses and all(u.startswith(("actions/checkout@", "actions/download-artifact@", "actions/upload-artifact@")) for u in uses), uses
    assert all(re.fullmatch(r"[^@]+@[0-9a-f]{40}", u) for u in uses)                 # pinned by commit
    for word in ("gradle", "pip ", "pip3", "npm", "curl", "wget", "setup-java", "setup-python", "brew", "apt-get"):
        assert word not in code, word
    assert "persist-credentials: false" in code
    assert code.index("check-before-signing.sh") < code.index("secrets.")           # checked before a key is unlocked
    assert "set -x" not in code and "echo \"$OLD_KEYSTORE" not in code


def test_the_build_job_that_runs_gradle_has_no_environment_and_no_secret():
    build = jobs(read("build.yml"))["android"]
    code = "\n".join(line for line in build.splitlines() if not line.strip().startswith("#"))
    assert "gradle -p android assembleRelease" in code
    assert "secrets." not in code and "environment:" not in code
