import json
import os
from typing import Literal
from pydantic import BaseModel, ConfigDict, model_validator
from app.agent.verifier_prompts import VERIFIER_PROMPT

class Verdict(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    status: Literal['approved', 'revise', 'insufficient']
    issues: list[str]
    corrected_answer: str | None

    @model_validator(mode='after')
    def check(self):
        if self.status == 'approved' and (self.issues or self.corrected_answer is not None):
            raise ValueError('Invalid approval')
        if self.status != 'approved' and not self.issues:
            raise ValueError('Missing issues')
        if self.status == 'revise' and not (self.corrected_answer or '').strip():
            raise ValueError('Missing correction')
        if self.status == 'insufficient' and self.corrected_answer is not None:
            raise ValueError('Unexpected correction')
        return self

class AnswerVerifier:
    def __init__(self, llm):
        self.client = llm.client
        self.model = os.getenv('OPENAI_VERIFIER_MODEL') or llm.model

    def verify(self, question, history, answer, evidence, usage):
        payload = json.dumps(dict(question=question, history=history or [], draft=answer, evidence=evidence), ensure_ascii=False, allow_nan=False)
        params = dict(model=self.model, messages=[{'role':'system','content':VERIFIER_PROMPT}, {'role':'user','content':payload}], response_format={'type':'json_object'}, max_completion_tokens=3500)
        if self.model.startswith('gpt-5.4'):
            params['reasoning_effort'] = 'none'
        response = self.client.chat.completions.create(**params)
        if response.usage:
            for key in usage:
                usage[key] += getattr(response.usage, key, 0) or 0
        choice = response.choices[0]
        if choice.finish_reason != 'stop' or not choice.message.content:
            raise RuntimeError('Incomplete verifier response')
        return Verdict.model_validate_json(choice.message.content)
