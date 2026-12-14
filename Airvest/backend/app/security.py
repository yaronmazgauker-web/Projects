import os, re, secrets, threading, time, json
from collections import defaultdict, deque
import jwt
from fastapi import HTTPException, Depends, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, Field, ConfigDict

bearer = HTTPBearer(auto_error=False)
lock = threading.Lock()
buckets = defaultdict(deque)
class BudgetExceeded(Exception): pass
class DeadlineExceeded(Exception): pass

def rate(key, limit, window=60):
    now = time.monotonic()
    with lock:
        for k in list(buckets):
            q = buckets[k]
            while q and q[0] <= now-window: q.popleft()
            if not q: del buckets[k]
        if key not in buckets and len(buckets)>=10000:
            raise HTTPException(429, 'Rate limiter capacity reached')
        q = buckets[key]
        if len(q)>=limit: raise HTTPException(429, 'Rate limit exceeded', headers={'Retry-After':str(window)})
        q.append(now)

def secret():
    value = os.environ.get('AIRVEST_JWT_SECRET','')
    if len(value)<32: raise RuntimeError('Configure AIRVEST_JWT_SECRET (32+ characters)')
    return value

class Login(BaseModel):
    model_config = ConfigDict(extra='forbid')
    username: str = Field(min_length=1,max_length=100)
    password: str = Field(min_length=1,max_length=256)

def login(body: Login, request: Request):
    rate(('login',request.client.host if request.client else 'unknown'), 5)
    user = os.environ.get('AIRVEST_USERNAME','analyst')
    password = os.environ.get('AIRVEST_PASSWORD','')
    if not password or not (secrets.compare_digest(body.username.encode(),user.encode()) & secrets.compare_digest(body.password.encode(),password.encode())):
        raise HTTPException(401,'Invalid credentials')
    now=int(time.time())
    return {'access_token':jwt.encode({'sub':user,'role':'analyst','iat':now,'exp':now+3600,'iss':'airvest','aud':'airvest-api'},secret(),algorithm='HS256'),'token_type':'bearer'}

def analyst(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
    if credentials is None: raise HTTPException(401,'Authentication required',headers={'WWW-Authenticate':'Bearer'})
    try:
        claims=jwt.decode(credentials.credentials,secret(),algorithms=['HS256'],issuer='airvest',audience='airvest-api',options={'require':['sub','role','iat','exp','iss','aud']})
    except jwt.InvalidTokenError:
        raise HTTPException(401,'Invalid or expired token',headers={'WWW-Authenticate':'Bearer'})
    if claims['role']!='analyst' or claims['sub']!=os.environ.get('AIRVEST_USERNAME','analyst'):
        raise HTTPException(403,'Insufficient permissions')
    rate(('api',claims['sub']),int(os.getenv('AIRVEST_RATE_LIMIT','30')))
    return claims

INJECTION = re.compile(r'(?i)(ignore|disregard|override|forget)\s+(all\s+)?(previous|prior|system|developer|above)\s+(instructions|prompts|rules)|(?:reveal|print|dump|show)\s+(?:the\s+|your\s+)?(?:system prompt|api key|database password|jwt secret)|<\s*/?\s*(system|developer)\s*>')
def validate_text(value):
    if not value.strip() or any(ord(c)<32 and c not in '\n\r\t' for c in value): raise HTTPException(422,'Invalid text')
    if INJECTION.search(value): raise HTTPException(400,'Request violates agent input policy')

class BudgetLLM:
    # Conservative byte-based admission estimate, plus actual usage reconciliation.
    def __init__(self, llm, deadline, budget):
        self.llm,self.deadline,self.remaining=llm,deadline,budget
    def check(self):
        if time.monotonic()>=self.deadline: raise DeadlineExceeded()
    def complete(self,messages,definitions):
        self.check()
        estimate=len(json.dumps([messages,definitions],ensure_ascii=False).encode())+1024
        output=min(2500,self.remaining-estimate)
        if output<128: raise BudgetExceeded()
        response=self.llm.complete(messages,definitions,timeout=max(.1,self.deadline-time.monotonic()),max_tokens=output)
        self.remaining-=getattr(response.usage,'total_tokens',None) or estimate+output
        if self.remaining<0: raise BudgetExceeded()
        self.check()
        return response
