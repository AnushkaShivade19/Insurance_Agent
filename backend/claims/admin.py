from django import forms
from django.contrib import admin
from django.urls import reverse
from django.utils.html import format_html, format_html_join
from django.utils.safestring import mark_safe

from .models import Claim, ClaimAssessment, ClaimDocument, ClaimStep, DocumentRequirement


class ClaimDocumentInline(admin.TabularInline):
    model = ClaimDocument
    extra = 0
    can_delete = False
    fields = readonly_fields = ('requirement', 'open_file', 'size', 'check_status', 'check_note', 'read_from_it', 'uploaded_at')

    def get_queryset(self, request):
        return super().get_queryset(request).defer('data').select_related('requirement')

    def has_add_permission(self, request, obj=None):
        return False

    @admin.display(description='File')
    def open_file(self, obj):
        return format_html('<a href="{}" target="_blank">{}</a>',
                           reverse('claim_document', args=[obj.pk]), obj.file_name)


    @admin.display(description='Read by the AI')
    def read_from_it(self, obj):
        facts = obj.facts or {}
        return format_html_join(mark_safe('<br>'), '{}: {}', [(k.replace('_', ' '), v) for k, v in facts.items() if v not in ('', 0)]) or '-'


class ClaimAssessmentInline(admin.StackedInline):
    """What the rules and the AI found. The reviewer decides."""
    model = ClaimAssessment
    extra = 0
    max_num = 0
    can_delete = False
    fields = readonly_fields = ('verdict', 'estimate', 'summary', 'check_list', 'clause_list', 'missing', 'complete', 'created_at')

    def has_add_permission(self, request, obj=None):
        return False

    @admin.display(description='Checks')
    def check_list(self, obj):
        return format_html_join(mark_safe('<br>'), '{} — <b>{}</b> {}',
                                [(c['code'].replace('_', ' '), c['status'], c['detail']) for c in obj.checks]) or '-'

    @admin.display(description='Clauses')
    def clause_list(self, obj):
        return format_html_join(mark_safe('<br>'), '<b>{}</b>: “{}” <a href="{}" target="_blank" rel="noopener">{}, page {}</a>',
                                [(c['effect'], c['quote'], c['url'], c['title'], c['page']) for c in obj.clauses]) or '-'


class ClaimForm(forms.ModelForm):
    class Meta:
        model = Claim
        fields = '__all__'

    def clean(self):
        data = super().clean()
        if data.get('status') == Claim.Status.REJECTED and not (data.get('admin_note') or '').strip():
            self.add_error('admin_note', "Tell the customer why, and name the policy term.")
        return data


@admin.register(Claim)
class ClaimAdmin(admin.ModelAdmin):
    form = ClaimForm
    list_display = ('id', 'policy', 'customer', 'status', 'first_opinion', 'claim_amount', 'submitted_at')
    readonly_fields = ('ai_consent_at',)
    list_filter = ('status', 'policy__product__product_type', 'date_filed')
    list_select_related = ('policy__user', 'policy__product')
    search_fields = ('policy__policy_number', 'policy__user__username', 'description')
    autocomplete_fields = ('policy',)
    inlines = [ClaimAssessmentInline, ClaimDocumentInline]

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related('assessments')

    @admin.display(description='First opinion')
    def first_opinion(self, obj):
        latest = next(iter(obj.assessments.all()), None)
        return latest.get_verdict_display() if latest else '-'

    @admin.display(description='Customer')
    def customer(self, obj):
        return obj.policy.user.username


@admin.register(DocumentRequirement)
class DocumentRequirementAdmin(admin.ModelAdmin):
    list_display = ('product_type', 'order', 'name', 'is_mandatory')
    list_filter = ('product_type', 'is_mandatory')


@admin.register(ClaimStep)
class ClaimStepAdmin(admin.ModelAdmin):
    list_display = ('product_type', 'step_number', 'description')
    list_filter = ('product_type',)
