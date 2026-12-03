"""Shared test helpers."""
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda

from insurance.models import InsuranceProduct, Policy

JPEG = b'\xff\xd8\xff\xe0' + b'0' * 64


def make_product(kind='CROP', **extra):
    return InsuranceProduct.objects.create(**{
        'name': f'{kind.title()} Plan', 'product_type': kind, 'description': f'Covers {kind.lower()} loss.',
        'key_features': 'Fast\nSimple', 'base_premium': 1200, 'coverage_amount': 100000,
        'min_entry_age': 18, 'max_entry_age': 60, **extra,
    })


def make_user(name='asha', **extra):
    user = User.objects.create_user(name, f'{name}@example.com', 'pass-12345-x', **extra)
    user.profile.phone_number, user.profile.city = '9876543210', 'Pune'
    user.profile.save()
    return user


def make_policy(user, product, number='BS-1', **extra):
    start = timezone.localdate() - timedelta(days=100)
    return Policy.objects.create(**{
        'user': user, 'product': product, 'policy_number': number, 'status': 'ACTIVE', 'start_date': start,
        'expiry_date': start + timedelta(days=365), 'premium_amount': 1200, 'sum_assured': 100000, **extra,
    })


def photo(name='photo.jpg', data=JPEG, content_type='image/jpeg'):
    return SimpleUploadedFile(name, data, content_type)


class FakeRouter:
    """Stands in for the small model: returns one Understanding per turn."""
    def __init__(self, *results):
        self.results = list(results)
        self.seen = []

    def with_structured_output(self, schema):
        def respond(messages):
            self.seen.append(messages)
            result = self.results.pop(0)
            if isinstance(result, Exception):
                raise result
            return schema(**{'language': '', 'search_query': 'query', 'questions': [], 'product_type': '', 'insurer': '', **result})
        return RunnableLambda(respond)


class FakeAgent:
    """Stands in for the large model: plays back a list of replies and records what it was given."""
    def __init__(self, *replies):
        self.replies = list(replies)
        self.seen = []
        self.tools = []
        self.forced = []

    def __call__(self, tools, force=False):
        self.tools.append([t.name for t in tools])
        self.forced.append(force)

        def respond(messages):
            self.seen.append(messages)
            reply = self.replies.pop(0)
            return reply if isinstance(reply, AIMessage) else AIMessage(reply)
        return RunnableLambda(respond)


def call(name, **args):
    return AIMessage('', tool_calls=[{'name': name, 'args': args, 'id': f'call-{name}'}])


def fake_llm(router, agent):
    return patch.multiple('core.llm', router_llm=lambda: router, agent_with_tools=agent)
