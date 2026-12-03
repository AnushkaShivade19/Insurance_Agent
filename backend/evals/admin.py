from django.contrib import admin

from chatbot.models import TurnTrace

from .models import EvalResult, EvalRun


@admin.register(TurnTrace)
class TurnTraceAdmin(admin.ModelAdmin):
    list_display = ("created_at", "channel", "language", "intent", "latency_ms", "tokens", "cache", "faithfulness",
                    "relevance", "feedback", "short_question")
    list_filter = ("channel", "intent", "language", "cache", "feedback", "logged_in")
    search_fields = ("question", "search_query", "judge_reason")
    date_hierarchy = "created_at"
    readonly_fields = [f.name for f in TurnTrace._meta.fields]

    @admin.display(description="Question")
    def short_question(self, trace):
        return trace.question[:80]

    def has_add_permission(self, request):
        return False


class EvalResultInline(admin.TabularInline):
    model = EvalResult
    fields = ("case_id", "language", "intent", "passed", "checks", "answer")
    readonly_fields = fields
    extra = 0
    can_delete = False


@admin.register(EvalRun)
class EvalRunAdmin(admin.ModelAdmin):
    list_display = ("started_at", "label", "dataset", "passed", "total", "avg_latency_ms", "avg_faithfulness", "avg_relevance")
    readonly_fields = [f.name for f in EvalRun._meta.fields]
    inlines = [EvalResultInline]
