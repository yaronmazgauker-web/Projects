import os
from dotenv import load_dotenv
from openai import OpenAI


class LLMClient:
    def __init__(self, model=None, client=None):
        load_dotenv()

        self.model = model or os.getenv(
            "OPENAI_MODEL", "gpt-5.4-mini"
        )

        self.reasoning_effort = os.getenv(
            "OPENAI_REASONING_EFFORT", "none"
        )

        self.client = client or OpenAI(
            timeout=45.0,
            max_retries=1,
        )

    def complete(self, messages, definitions, timeout=None, max_tokens=2500):
        params = {
            "model": self.model,
            "messages": messages,
            "tools": [
                {"type": "function", "function": d}
                for d in definitions
            ],
            "tool_choice": "auto",
            "max_completion_tokens": max_tokens,
        }

        if self.model.startswith("gpt-5.4"):
            params["reasoning_effort"] = (
                self.reasoning_effort
            )

        client = self.client if timeout is None else self.client.with_options(timeout=timeout, max_retries=0)
        return client.chat.completions.create(**params)