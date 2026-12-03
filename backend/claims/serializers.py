from rest_framework import serializers

from insurance import catalog

from .models import Claim


class ClaimSummarySerializer(serializers.ModelSerializer):
    policy_number = serializers.CharField(source="policy.policy_number")
    product_name = serializers.SerializerMethodField()
    product_type = serializers.CharField(source="policy.product.product_type")
    status_label = serializers.CharField(source="get_status_display")

    class Meta:
        model = Claim
        fields = ["id", "policy_number", "product_name", "product_type", "status", "status_label",
                  "claim_amount", "incident_date", "date_filed", "submitted_at"]

    def get_product_name(self, claim) -> str:
        return catalog.local(claim.policy.product.name, self.context.get("language", "en"))


class ClaimInputSerializer(serializers.Serializer):
    """Shape only. The rules (cover, dates, ownership) are in services.py."""
    policy_number = serializers.CharField(max_length=50, required=False)
    incident_date = serializers.DateField(required=False)
    amount = serializers.DecimalField(max_digits=10, decimal_places=2, required=False)
    description = serializers.CharField(max_length=4000, min_length=10, required=False)
