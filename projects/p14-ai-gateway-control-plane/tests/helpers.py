from app.audit import AuditLog
from app.clock import SimClock
from app.config import load_config
from app.gateway import Gateway, with_settings
from app.models import Request
from app.providers import MockProvider

CFG = load_config()


def make(cfg=CFG, audit=None, **settings):
    clock = SimClock()
    provider = MockProvider(clock)
    return Gateway(with_settings(cfg, **settings), provider, clock, audit or AuditLog(clock)), provider, clock


def req(prompt="Summarize the meeting.", tenant="retail-assistant", task="summarize", **kw):
    return Request(tenant, "user-1", task, prompt, **kw)
