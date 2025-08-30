import re
from typing import List


class TemplateValidator:
    def __init__(self, required_placeholders: bool = True):
        self.required_placeholders = required_placeholders

    def validate(self, prompt: str) -> List[str]:
        issues = []
        placeholder_pattern = r"\{[a-zA-Z0-9_]+\}"

        if self.required_placeholders and not re.search(placeholder_pattern, prompt):
            issues.append("Prompt does not contain any required placeholders like `{variable}`")

        return issues

