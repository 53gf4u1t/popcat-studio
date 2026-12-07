"""Entry point for `uv run popcat-validate`."""

import importlib.util
from pathlib import Path

_SCRIPT = Path(__file__).resolve().parents[1] / "validate_step_output.py"


def main() -> None:
    spec = importlib.util.spec_from_file_location("popcat_validate_impl", _SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.main()


if __name__ == "__main__":
    main()
