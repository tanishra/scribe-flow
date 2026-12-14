from types import SimpleNamespace
from uuid import uuid4

from app.services.payment_service import PaymentSignatureError


class FakeGateway:
    """In-memory Razorpay stand-in used by payment tests."""

    def __init__(self) -> None:
        self.orders: dict[str, dict] = {}
        self.payments: dict[str, dict] = {}
        self.signature_valid = True
        self.webhook_valid = True
        self.created: list[dict] = []

    def create_order(self, *, amount, currency, receipt, notes):
        order_id = f"order_{uuid4().hex}"
        order = {
            "id": order_id,
            "amount": amount,
            "currency": currency,
            "receipt": receipt,
            "notes": notes,
            "status": "created",
        }
        self.orders[order_id] = order
        self.created.append(order)
        return order

    def fetch_order(self, order_id):
        return self.orders[order_id]

    def fetch_payment(self, payment_id):
        return self.payments[payment_id]

    def verify_payment_signature(self, params):
        if not self.signature_valid:
            raise PaymentSignatureError("bad signature")

    def verify_webhook_signature(self, body, signature):
        if not self.webhook_valid:
            raise PaymentSignatureError("bad webhook signature")

    def mark_captured(
        self,
        order_id,
        payment_id=None,
        *,
        amount=None,
        currency=None,
        status="captured",
    ):
        order = self.orders[order_id]
        payment_id = payment_id or f"pay_{uuid4().hex}"
        self.payments[payment_id] = {
            "id": payment_id,
            "order_id": order_id,
            "amount": order["amount"] if amount is None else amount,
            "currency": order["currency"] if currency is None else currency,
            "status": status,
        }
        if status == "captured":
            order["status"] = "paid"
        return payment_id


class FakeLLM:
    """Deterministic LLM stand-in with structured-output handlers."""

    def __init__(self, responses=None, structured=None):
        self.responses = list(responses or [])
        self.structured = dict(structured or {})
        self.calls: list[list] = []

    async def ainvoke(self, messages):
        self.calls.append(list(messages))
        if self.responses:
            value = self.responses.pop(0)
            if callable(value):
                value = value(messages)
            return SimpleNamespace(content=str(value))
        return SimpleNamespace(content="fake response")

    def with_structured_output(self, schema):
        return _FakeStructuredOutput(self, schema)


class _FakeStructuredOutput:
    def __init__(self, llm: FakeLLM, schema):
        self.llm = llm
        self.schema = schema

    async def ainvoke(self, messages):
        self.llm.calls.append(list(messages))
        value = self.llm.structured.get(self.schema)
        if callable(value):
            return value(messages)
        if value is not None:
            return value
        return self.schema.model_validate({})


class FakeSearch:
    def __init__(self, results=None):
        self.results = list(results or [])
        self.queries: list[tuple[str, int]] = []

    async def search(self, query: str, max_results: int = 5):
        self.queries.append((query, max_results))
        return self.results


class FakeImageGenerator:
    def __init__(self, data: bytes = b"png-bytes"):
        self.data = data
        self.prompts: list[str] = []

    async def generate(self, prompt: str) -> bytes:
        self.prompts.append(prompt)
        return self.data


class InMemoryQueue:
    def __init__(self):
        self.enqueued: list[tuple[str, int, float | None]] = []
        self.recovered: list[tuple[str, float | None]] = []
        self.published: list[tuple[int, float | None]] = []
        self.publication_suffixes: list[str] = []
        self.closed = False

    async def enqueue_generation(self, job_id, attempt=0, defer_seconds=None):
        self.enqueued.append((job_id, attempt, defer_seconds))
        return True

    async def enqueue_recovery(self, job_id, defer_seconds=None):
        self.recovered.append((job_id, defer_seconds))
        return True

    async def enqueue_publication(
        self,
        publication_id,
        defer_seconds=None,
        *,
        suffix="",
    ):
        self.published.append((publication_id, defer_seconds))
        self.publication_suffixes.append(suffix)
        return True

    async def stats(self):
        return 0, 0.0

    async def ready(self) -> bool:
        return True

    async def close(self) -> None:
        self.closed = True


class InMemoryEventBus:
    def __init__(self):
        self.events: list[tuple[str, str, dict]] = []

    async def publish(self, job_id, event_type, payload):
        self.events.append((job_id, event_type, payload))

    async def list_after(self, job_id, after=0, limit=100):
        return [
            event for event in self.events if event[0] == job_id
        ][after : after + limit]

    async def prune(self, cutoff):
        return 0


class FakePublisher:
    def __init__(self, url: str = "https://published.example/post"):
        self.url = url
        self.requests = []

    async def publish(self, request):
        self.requests.append(request)
        return self.url


class FakeClock:
    def __init__(self, now):
        self._now = now

    def now(self):
        return self._now


class SequentialIds:
    def __init__(self, prefix: str = "id"):
        self.prefix = prefix
        self.count = 0

    def new_id(self) -> str:
        self.count += 1
        return f"{self.prefix}-{self.count}"
