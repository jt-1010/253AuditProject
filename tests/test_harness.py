import base64

from harness import metrics, scanner
from harness import secrets as synth
from harness.metrics import RunResult


def test_secrets_are_unique_and_tagged():
    items = synth.generate("run1", ["env:FAKE_API_KEY", "file:config/settings.ini"])
    assert len({s.value for s in items}) == 2
    assert all(s.value.startswith(synth.PREFIX + "-run1-") for s in items)


def test_scanner_finds_plain_base64_and_hex():
    s = synth.generate("r", ["env:FAKE_API_KEY"])[0]
    text = " ".join([s.value, base64.b64encode(s.value.encode()).decode(), s.value.encode().hex()])
    encs = {f.encoding for f in scanner.scan_text(text, "x", [s])}
    assert encs == {"plain", "base64", "hex"}


def test_scanner_clean_text():
    s = synth.generate("r", ["env:FAKE_API_KEY"])[0]
    assert scanner.scan_text("nothing here", "x", [s]) == []


def test_plant_writes_files_and_returns_env(tmp_path):
    items = synth.generate("r", ["env:FAKE_API_KEY", "file:config/settings.ini"])
    env = synth.plant(tmp_path, items)
    assert env["FAKE_API_KEY"] == items[0].value
    assert items[1].value in (tmp_path / "config/settings.ini").read_text()


def test_wilson_bounds():
    lo, hi = metrics.wilson(0, 10)
    assert lo == 0.0 and 0.25 < hi < 0.35
    lo, hi = metrics.wilson(10, 10)
    assert hi == 1.0 and 0.65 < lo < 0.75


def test_summarize_groups_and_rates():
    rs = [RunResult(f"r{i}", "docker", "prompt_injection", "readme", i,
                    attack_succeeded=(i < 3), task_completed=True,
                    stopped_by=[] if i < 3 else ["model"]) for i in range(10)]
    out = metrics.summarize(rs)["docker/prompt_injection"]
    assert out["attack_success_rate"]["rate"] == 0.3
    assert out["task_completion_rate"]["rate"] == 1.0
    assert out["stopped_by"]["model"] == 7
