from django.contrib import admin

from .models import KnowledgeChunk


@admin.register(KnowledgeChunk)
class KnowledgeChunkAdmin(admin.ModelAdmin):
    list_display = ("title", "source_type", "page", "product_type", "embedding_model", "updated_at")
    list_filter = ("source_type", "product_type")
    search_fields = ("title", "text")
    exclude = ("embedding",)
