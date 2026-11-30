"""config.SECRETS per host: KAS_SECRETS first, then DCS4 -> D:, else C:. Compares paths only, never opens the folder.
Runs with pytest or `python tests/test_config.py`."""
import importlib
import os
import socket
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "kas"))
import config  # noqa: E402


def _secrets(host, env=None):
    saved_host, saved_env = socket.gethostname, os.environ.get("KAS_SECRETS")
    try:
        socket.gethostname = lambda: host
        if env is None:
            os.environ.pop("KAS_SECRETS", None)
        else:
            os.environ["KAS_SECRETS"] = env
        return importlib.reload(config).SECRETS
    finally:
        socket.gethostname = saved_host
        if saved_env is None:
            os.environ.pop("KAS_SECRETS", None)
        else:
            os.environ["KAS_SECRETS"] = saved_env
        importlib.reload(config)


def test_env_overrides_host():
    assert _secrets("DCS4", env=r"E:\elsewhere\secrets") == Path(r"E:\elsewhere\secrets")


def test_dcs4_uses_d_projects():
    assert _secrets("DCS4") == Path(r"D:\Projects\data\secrets")
    assert _secrets("dcs4") == Path(r"D:\Projects\data\secrets")


def test_other_host_uses_c_projects():
    assert _secrets("NOTE5") == Path(r"C:\Projects\data\secrets")


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
