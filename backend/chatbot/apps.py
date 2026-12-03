from django.apps import AppConfig


class ChatbotConfig(AppConfig):
    """The conversation: the agent, its tools and the chat API."""
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'chatbot'
