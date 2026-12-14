import logging
import os
from functools import lru_cache
from time import perf_counter, monotonic
from sqlalchemy import text
from app.security import analyst, validate_text, BudgetLLM, BudgetExceeded, DeadlineExceeded

from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, ConfigDict
from app.database import get_db
from app.agent.tools import AgentTools
from app.agent.registry import ToolRegistry
from app.agent.llm_client import LLMClient
from app.agent.service import AgentService

router = APIRouter(prefix='/api', tags=['chat'])
logger = logging.getLogger(__name__)

class Message(BaseModel):
    model_config = ConfigDict(extra='forbid')
    role: Literal['user','assistant']
    content: str = Field(min_length=1,max_length=12000)

class ChatRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    question: str = Field(min_length=1,max_length=4000)
    debug: bool = False
    history: list[Message] = Field(default_factory=list,max_length=12)

@lru_cache(maxsize=1)
def shared_llm():
    return LLMClient()

class LazyLLM:
    def complete(self, messages, definitions, **kwargs):
        return shared_llm().complete(messages, definitions, **kwargs)

@router.post('/chat')
def chat(request: ChatRequest, db=Depends(get_db), principal=Depends(analyst)):
    validate_text(request.question)
    for message in request.history: validate_text(message.content)
    if sum(len(m.content) for m in request.history)>24000: raise HTTPException(422,detail="History too large")
    deadline=monotonic()+float(os.getenv("AIRVEST_REQUEST_TIMEOUT","60"))
    try:
        started = perf_counter()
        llm = BudgetLLM(LazyLLM(), deadline, int(os.getenv("AIRVEST_TOKEN_BUDGET","240000")))
        verifier = None
        if db.bind.dialect.name == "postgresql":
            db.execute(text("SET LOCAL statement_timeout = '10s'"))
        # Public endpoint deliberately disables the optional unbudgeted verifier.
        service = AgentService(ToolRegistry(AgentTools(db)), llm, verifier=verifier)
        setup_seconds = perf_counter() - started
        result = service.answer(request.question,[m.model_dump() for m in request.history], debug=False)
        result.setdefault('timing', {}).update(api_setup_seconds=setup_seconds, api_handler_seconds=perf_counter()-started)
        llm.check()
        return result
    except BudgetExceeded:
        raise HTTPException(429,detail="Request token budget exceeded")
    except DeadlineExceeded:
        raise HTTPException(504,detail="Analysis deadline exceeded")
    except HTTPException:
        raise
    except Exception:
        if monotonic() >= deadline: raise HTTPException(504,detail="Analysis deadline exceeded")
        logger.exception('Chat request failed')
        raise HTTPException(status_code=502,detail='Unable to complete analysis request')
