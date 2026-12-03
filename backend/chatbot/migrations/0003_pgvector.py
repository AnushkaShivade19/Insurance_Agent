"""A pgvector column and index. PostgreSQL only: SQLite keeps vectors in the JSON field."""
from django.conf import settings
from django.db import migrations


def forward(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    size = int(settings.EMBEDDING_DIMENSIONS)
    schema_editor.execute("CREATE EXTENSION IF NOT EXISTS vector")
    schema_editor.execute(f"ALTER TABLE chatbot_knowledgechunk ADD COLUMN IF NOT EXISTS vector vector({size})")
    schema_editor.execute(
        "CREATE INDEX IF NOT EXISTS chatbot_chunk_vector_hnsw ON chatbot_knowledgechunk USING hnsw (vector vector_cosine_ops)")


def backward(apps, schema_editor):
    if schema_editor.connection.vendor == "postgresql":
        schema_editor.execute("ALTER TABLE chatbot_knowledgechunk DROP COLUMN IF EXISTS vector")


class Migration(migrations.Migration):
    dependencies = [("chatbot", "0002_policy_documents")]
    operations = [migrations.RunPython(forward, backward)]
