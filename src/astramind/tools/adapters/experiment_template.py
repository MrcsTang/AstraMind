from __future__ import annotations

from astramind.tools.base import ToolResult, tool_ok


TEMPLATES = {
    "pytorch": {
        "train_entry": "train.py",
        "eval_entry": "evaluate.py",
        "config": "configs/default.yaml",
        "suggested_modules": ["models/", "datasets/", "trainer/", "metrics/"],
    },
    "lightning": {
        "train_entry": "train_lightning.py",
        "eval_entry": "evaluate_lightning.py",
        "config": "configs/lightning.yaml",
        "suggested_modules": ["pl_modules/", "datamodules/", "callbacks/", "loggers/"],
    },
}


def get_experiment_template(framework: str = "pytorch") -> ToolResult:
    key = framework.strip().lower()
    template = TEMPLATES.get(key) or TEMPLATES["pytorch"]
    return tool_ok("experiment_template", {"framework": key, "template": template})
