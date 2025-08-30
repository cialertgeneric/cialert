import re
from typing import List


class VerbValidator:
    def __init__(self, disallowed_verbs: List[str]):
        self.disallowed_verbs = disallowed_verbs

    def validate(self, prompt: str) -> List[str]:
        issues = []
        prompt_lower = prompt.lower()

        for verb in self.disallowed_verbs:
            pattern = r'\b' + re.escape(verb) + r'\b'
            if re.search(pattern, prompt_lower):
                issues.append(f"Disallowed verb found: '{verb}'")

        return issues

