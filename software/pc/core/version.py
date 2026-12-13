"""Desktop release version, independent of the bundled bridge firmware."""
from pathlib import Path
import tomllib

with (Path(__file__).resolve().parents[1] / "pyproject.toml").open("rb") as file:
    APP_VERSION = tomllib.load(file)["project"]["version"]
