"""The demo build (made-up internet, tools/demo/patch_phone.py) is made only inside the Demo pictures workflow.
If it were ever committed, a release would ship an app that can't reach the real internet: this stops that."""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = os.path.join(ROOT, "android", "app", "src", "main", "python")


def test_the_phone_bridge_is_not_the_demo_build():
    with open(os.path.join(PY, "sevbify_bridge.py"), encoding="utf-8") as f:
        assert "DEMO BUILD" not in f.read()
    assert not os.path.exists(os.path.join(PY, "sevbify_demo"))
