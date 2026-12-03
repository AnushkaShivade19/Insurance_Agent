from django.contrib import admin

from .models import (
    FAQ,
    AgentRequest,
    Article,
    InsuranceProduct,
    Payment,
    Policy,
    PolicyDocument,
    ProductTranslation,
    UserDocument,
)


class ProductTranslationInline(admin.TabularInline):
    model = ProductTranslation
    extra = 0


@admin.register(InsuranceProduct)
class InsuranceProductAdmin(admin.ModelAdmin):
    list_display = ('name', 'product_type', 'base_premium', 'coverage_amount', 'is_active')
    list_filter = ('product_type', 'is_active')
    search_fields = ('name', 'description')
    inlines = [ProductTranslationInline]


@admin.register(Policy)
class PolicyAdmin(admin.ModelAdmin):
    list_display = ('policy_number', 'user', 'product', 'status', 'start_date', 'expiry_date')
    list_filter = ('status', 'product')
    list_select_related = ('user', 'product')
    search_fields = ('policy_number', 'user__username')


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ('transaction_id', 'user', 'policy', 'amount', 'status', 'payment_date')
    list_filter = ('status', 'payment_method')
    list_select_related = ('user', 'policy')


@admin.register(AgentRequest)
class AgentRequestAdmin(admin.ModelAdmin):
    list_display = ('user', 'product', 'phone_number', 'preferred_language', 'status', 'request_date')
    list_filter = ('status',)
    list_select_related = ('user', 'product')


@admin.register(Article)
class ArticleAdmin(admin.ModelAdmin):
    list_display = ('title', 'publication_date', 'is_active')
    list_filter = ('is_active',)


@admin.register(FAQ)
class FAQAdmin(admin.ModelAdmin):
    list_display = ('question', 'category', 'is_active')
    list_filter = ('is_active', 'category')
    search_fields = ('question', 'answer')


@admin.register(PolicyDocument)
class PolicyDocumentAdmin(admin.ModelAdmin):
    list_display = ('title', 'insurer', 'product_type', 'kind', 'uin', 'pages')
    list_filter = ('product_type', 'kind', 'insurer')
    search_fields = ('title', 'insurer', 'uin')

    def has_add_permission(self, request):
        return False  # they come from data/policy_documents.json


admin.site.register(UserDocument)
