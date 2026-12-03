"""Test runs. Every answer's own trace is chatbot.TurnTrace: models, time, tokens, cache, guardrails, sources,
automatic checks, the judge's scores (judge_turns) and the customer's thumbs up or down.

EvalRun     one run of the fixed test questions (run_evals), with an EvalResult per question.
"""
from django.db import models

from chatbot.models import TurnTrace


class EvalRun(models.Model):
    label = models.CharField(max_length=120, blank=True)
    dataset = models.CharField(max_length=200)
    models_used = models.JSONField(default=list, blank=True)
    total = models.PositiveIntegerField(default=0)
    passed = models.PositiveIntegerField(default=0)
    avg_latency_ms = models.PositiveIntegerField(default=0)
    avg_faithfulness = models.FloatField(null=True, blank=True)
    avg_relevance = models.FloatField(null=True, blank=True)
    started_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-started_at"]

    @property
    def pass_rate(self):
        return self.passed / self.total if self.total else 0.0

    def __str__(self):
        return f"{self.started_at:%Y-%m-%d %H:%M} {self.label or self.dataset}: {self.passed}/{self.total}"


class EvalResult(models.Model):
    run = models.ForeignKey(EvalRun, on_delete=models.CASCADE, related_name="results")
    case_id = models.CharField(max_length=80)
    question = models.TextField()
    language = models.CharField(max_length=5)
    expected = models.JSONField(default=dict)
    intent = models.CharField(max_length=20, blank=True)
    answer = models.TextField(blank=True)
    passed = models.BooleanField(default=False)
    checks = models.JSONField(default=dict, help_text="Each check and whether it passed")
    trace = models.ForeignKey(TurnTrace, null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        ordering = ["run", "id"]

    def __str__(self):
        return f"{self.case_id}: {'pass' if self.passed else 'FAIL'}"
