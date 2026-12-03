from rest_framework import serializers

from . import catalog
from .models import FAQ, Article, InsuranceProduct, Policy, PolicyDocument


def lines(text):
    return [line.strip() for line in text.splitlines() if line.strip()]


class ProductSerializer(serializers.ModelSerializer):
    """Give `language` in the context to get the curated translation when there is one."""
    type_label = serializers.CharField(source="get_product_type_display")
    name = serializers.SerializerMethodField()
    description = serializers.SerializerMethodField()
    features = serializers.SerializerMethodField()
    icon = serializers.SerializerMethodField()
    brochure = serializers.SerializerMethodField()

    class Meta:
        model = InsuranceProduct
        fields = ["id", "name", "product_type", "type_label", "description", "features", "base_premium",
                  "coverage_amount", "min_entry_age", "max_entry_age", "icon", "brochure"]

    def _translation(self, product):
        language = self.context.get("language", "en")
        if language == "en":
            return None
        return next((t for t in product.translations.all() if t.language == language), None)

    def get_name(self, product) -> str:
        return catalog.local(product.name, self.context.get("language", "en"))

    def get_description(self, product) -> str:
        translation = self._translation(product)
        return translation.translated_description if translation else product.description

    def get_features(self, product) -> list[str]:
        translation = self._translation(product)
        return lines(translation.translated_key_features if translation else product.key_features)

    def get_icon(self, product) -> str:
        return product.icon.url if product.icon else ""

    def get_brochure(self, product) -> str:
        return product.brochure.url if product.brochure else ""


class PolicySerializer(serializers.ModelSerializer):
    """Give `language` in the context to get the product's name in that language's script."""
    product_name = serializers.SerializerMethodField()
    product_type = serializers.CharField(source="product.product_type")
    status_label = serializers.CharField(source="get_status_display")
    days_left = serializers.SerializerMethodField()
    can_renew = serializers.SerializerMethodField()

    class Meta:
        model = Policy
        fields = ["id", "policy_number", "product_name", "product_type", "status", "status_label", "start_date",
                  "expiry_date", "premium_amount", "sum_assured", "is_due_for_renewal", "days_left", "can_renew",
                  "premium_frequency", "next_payment_due_date", "nominee_name", "nominee_relation", "nominee_age"]

    def get_product_name(self, policy) -> str:
        return catalog.local(policy.product.name, self.context.get("language", "en"))

    def get_days_left(self, policy):
        from .services import days_left
        return days_left(policy)

    def get_can_renew(self, policy):
        from .services import can_renew
        return can_renew(policy)


class FAQSerializer(serializers.ModelSerializer):
    class Meta:
        model = FAQ
        fields = ["id", "question", "answer", "category"]


class ArticleSerializer(serializers.ModelSerializer):
    image = serializers.SerializerMethodField()

    class Meta:
        model = Article
        fields = ["id", "title", "content", "image", "publication_date"]

    def get_image(self, article) -> str:
        return article.featured_image.url if article.featured_image else ""


class PolicyDocumentSerializer(serializers.ModelSerializer):
    type_label = serializers.CharField(source="get_product_type_display")

    class Meta:
        model = PolicyDocument
        fields = ["slug", "title", "insurer", "product_type", "type_label", "kind", "uin", "source_url", "pages"]
