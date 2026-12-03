import uuid

from django.contrib.auth.models import User
from django.db import models


class Conversation(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, null=True, blank=True, on_delete=models.CASCADE, related_name='conversations')
    language = models.CharField(max_length=5, default='en')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at']

    def __str__(self):
        return f"{self.user or 'Guest'} - {self.id}"


class Message(models.Model):
    class Role(models.TextChoices):
        USER = 'user', 'User'
        ASSISTANT = 'assistant', 'Assistant'

    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name='messages')
    role = models.CharField(max_length=10, choices=Role.choices)
    content = models.TextField()
    intent = models.CharField(max_length=20, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at', 'id']

    def __str__(self):
        return f"{self.role}: {self.content[:50]}"


class AnswerCache(models.Model):
    """A saved answer to a public question, found again by meaning (see chatbot/cache.py)."""
    query = models.TextField(help_text="The question as one English search query")
    key = models.CharField(max_length=64, db_index=True, help_text="Hash of the normalised query, for exact matches")
    language = models.CharField(max_length=5)
    intent = models.CharField(max_length=20)
    product_type = models.CharField(max_length=20, blank=True)
    knowledge_version = models.CharField(max_length=40)
    embedding = models.JSONField(null=True, blank=True)
    embedding_model = models.CharField(max_length=80, blank=True)
    answer = models.TextField()
    cards = models.JSONField(default=list, blank=True)
    sources = models.JSONField(default=list, blank=True)
    hits = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    last_hit_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(db_index=True)

    class Meta:
        indexes = [models.Index(fields=["language", "intent", "product_type", "knowledge_version"])]

    def __str__(self):
        return f"[{self.language}] {self.query[:60]}"


class TurnTrace(models.Model):
    """How one answer was made and how good it was. Judged and summarised by the evals app."""
    class Channel(models.TextChoices):
        WEB = "web", "Website / app"
        MCP = "mcp", "MCP tool"
        EVAL = "eval", "Test run"

    message = models.OneToOneField(Message, on_delete=models.CASCADE, related_name="trace")
    channel = models.CharField(max_length=8, choices=Channel.choices, default=Channel.WEB)
    question = models.TextField(help_text="What the customer asked, with personal numbers removed")
    search_query = models.TextField(blank=True, help_text="The question as Sakhi understood it, in English")
    language = models.CharField(max_length=5)
    intent = models.CharField(max_length=20, blank=True)
    logged_in = models.BooleanField(default=False)

    latency_ms = models.PositiveIntegerField(default=0)
    models_used = models.JSONField(default=list, blank=True, help_text="Every model call: step, model, ms, tokens, ok")
    tokens = models.PositiveIntegerField(default=0)
    cache = models.CharField(max_length=8, default="skip", help_text="Semantic cache: skip, hit, miss or stored")
    cache_similarity = models.FloatField(default=0)
    guardrails = models.JSONField(default=list, blank=True, help_text="Flags raised by chatbot/guardrails.py")
    sources = models.JSONField(default=list, blank=True)
    evidence = models.TextField(blank=True, help_text="What retrieval and tools found, for the judge")
    checks = models.JSONField(default=dict, blank=True, help_text="Automatic checks made while answering")

    faithfulness = models.FloatField(null=True, blank=True, help_text="0 to 1: the answer says only what the evidence supports")
    relevance = models.FloatField(null=True, blank=True, help_text="0 to 1: the answer answers the question")
    judge_reason = models.TextField(blank=True)
    judge_model = models.CharField(max_length=120, blank=True)
    judged_at = models.DateTimeField(null=True, blank=True)

    feedback = models.SmallIntegerField(null=True, blank=True, help_text="1 helpful, -1 not helpful")
    feedback_note = models.CharField(max_length=500, blank=True)
    feedback_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["intent", "created_at"]), models.Index(fields=["judged_at"])]

    def __str__(self):
        return f"{self.created_at:%Y-%m-%d %H:%M} [{self.language}/{self.intent}] {self.question[:50]}"
