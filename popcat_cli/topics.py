"""Entry point for `uv run popcat-topics`."""

import importlib.util
from pathlib import Path

_SCRIPT = Path(__file__).resolve().parents[1] / "01_ChooseTopic" / "list_past_topics.py"


def main() -> None:
    spec = importlib.util.spec_from_file_location("popcat_topics_impl", _SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.main()


if __name__ == "__main__":
    main()
