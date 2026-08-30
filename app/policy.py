"""Loads and serves per-use-case policies from config/policies.yaml."""
from pathlib import Path
import yaml

_CONFIG_PATH = Path(__file__).parent / "config" / "policies.yaml"


class PolicyStore:
    def __init__(self, path: Path = _CONFIG_PATH):
        with open(path, "r") as f:
            raw = yaml.safe_load(f)
        self.use_cases = raw["use_cases"]
        self.hard_override = raw["hard_override"]

    def get(self, use_case: str) -> dict:
        if use_case not in self.use_cases:
            raise KeyError(
                f"Unknown use_case '{use_case}'. Known: {list(self.use_cases)}"
            )
        return self.use_cases[use_case]

    def list_use_cases(self):
        return list(self.use_cases.keys())


policy_store = PolicyStore()
