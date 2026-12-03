from django.db import models


class KnowledgeChunk(models.Model):
    """One searchable piece of text with its embedding.

    On PostgreSQL the vector is in a pgvector column (chatbot migration 0003, vectors.py). Elsewhere it is in `embedding`.
    """
    source_type = models.CharField(max_length=20)
    source_id = models.CharField(max_length=100)
    chunk_index = models.PositiveIntegerField(default=0)
    title = models.CharField(max_length=250)
    text = models.TextField()
    product_type = models.CharField(max_length=20, blank=True, db_index=True)
    url = models.CharField(max_length=650, blank=True)
    page = models.PositiveIntegerField(null=True, blank=True)  # in a PDF
    content_hash = models.CharField(max_length=64)
    embedding = models.JSONField(null=True, blank=True)
    embedding_model = models.CharField(max_length=80, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "chatbot_knowledgechunk"  # created by the chatbot app before this app existed
        constraints = [
            models.UniqueConstraint(fields=['source_type', 'source_id', 'chunk_index'], name='unique_knowledge_chunk'),
        ]

    def __str__(self):
        return f"{self.title} [{self.source_type}]"
