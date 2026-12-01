"""describe_course passes one output cap (NUM_PREDICT, env KAS_DESCRIBE_NUM_PREDICT) to every part call."""
import importlib
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "kas"))
import describe_course as D  # noqa: E402


def _capture(mod):
    seen = []

    def fake(model, system, user, schema, **kw):
        seen.append(kw)
        return {"summary": "s", "key_points": [], "facts": {}}, {}
    saved = mod.chat_json
    mod.chat_json = fake
    try:
        mod.label_part("T", [(1, "[00:01] linha"), (2, "[00:02] outra")], mod.MODEL)
    finally:
        mod.chat_json = saved
    return seen


def test_default_cap_covers_measured_long_parts():
    assert D.NUM_PREDICT >= 3408 * 1.15                    # measured worst output (item:433 part 4) + 15 %
    kw = _capture(D)[0]
    assert kw["num_predict"] == D.NUM_PREDICT and kw["num_ctx"] == 12288
    assert 6877 + D.NUM_PREDICT <= kw["num_ctx"]           # worst measured prompt + cap fits the context


def test_env_override():
    os.environ["KAS_DESCRIBE_NUM_PREDICT"] = "4321"
    try:
        m = importlib.reload(D)
        assert m.NUM_PREDICT == 4321 and _capture(m)[0]["num_predict"] == 4321
    finally:
        del os.environ["KAS_DESCRIBE_NUM_PREDICT"]
        importlib.reload(D)
