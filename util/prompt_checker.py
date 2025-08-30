import yaml
from validators.verb_validator import VerbValidator
from validators.prompt_validator import TemplateValidator


class PromptChecker:
    def __init__(self, config_path: str):
        with open(config_path, "r") as f:
            config = yaml.safe_load(f)

        self.verb_validator = VerbValidator(config.get("disallowed_verbs", []))
        self.template_validator = TemplateValidator(config.get("prompt_template_format", {}).get("required_placeholders", True))

    def check(self, prompt: str) -> list:
        issues = []
        issues += self.verb_validator.validate(prompt)
        issues += self.template_validator.validate(prompt)
        return issues

