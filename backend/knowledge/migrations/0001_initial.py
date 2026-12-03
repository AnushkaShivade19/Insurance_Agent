"""The passages table moves here from the chatbot app. Only Django's record changes: the table stays as it is."""
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True
    dependencies = [("chatbot", "0003_pgvector")]

    operations = [
        migrations.SeparateDatabaseAndState(state_operations=[
            migrations.CreateModel(
                name="KnowledgeChunk",
                fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("source_type", models.CharField(max_length=20)),
                ("source_id", models.CharField(max_length=100)),
                ("chunk_index", models.PositiveIntegerField(default=0)),
                ("title", models.CharField(max_length=250)),
                ("text", models.TextField()),
                ("product_type", models.CharField(blank=True, db_index=True, max_length=20)),
                ("url", models.CharField(blank=True, max_length=650)),
                ("page", models.PositiveIntegerField(blank=True, null=True)),
                ("content_hash", models.CharField(max_length=64)),
                ("embedding", models.JSONField(blank=True, null=True)),
                ("embedding_model", models.CharField(blank=True, max_length=80)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ],
                options={
                    "db_table": "chatbot_knowledgechunk",
                    "constraints": [models.UniqueConstraint(fields=("source_type", "source_id", "chunk_index"), name="unique_knowledge_chunk")],
                },
            ),
        ]),
    ]
