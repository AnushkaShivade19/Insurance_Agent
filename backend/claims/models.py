from django.db import models

from insurance.models import InsuranceProduct, Policy


class Claim(models.Model):
    class Status(models.TextChoices):
        DRAFT = 'DRAFT', 'Draft'
        FILED = 'FILED', 'Filed'
        IN_REVIEW = 'IN_REVIEW', 'In Review'
        MORE_INFO = 'MORE_INFO', 'More Information Needed'
        APPROVED = 'APPROVED', 'Approved'
        REJECTED = 'REJECTED', 'Rejected'

    ACTIONABLE = (Status.FILED, Status.IN_REVIEW, Status.MORE_INFO)
    EDITABLE = (Status.DRAFT, Status.MORE_INFO)

    policy = models.ForeignKey(Policy, on_delete=models.CASCADE, related_name='claims')
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT, db_index=True)
    claim_amount = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    incident_date = models.DateField(null=True, blank=True)
    description = models.TextField(blank=True, help_text="What happened, in the customer's own words")

    # Kept for claims filed before documents had their own table.
    evidence_image = models.ImageField(upload_to='claims/evidence/', blank=True)

    admin_note = models.TextField(blank=True, help_text="Shown to the customer. Required when a claim is rejected: name the policy term.")
    ai_consent_at = models.DateTimeField(null=True, blank=True, help_text="When the customer agreed that documents may be read by the AI service")
    date_filed = models.DateTimeField(auto_now_add=True)
    submitted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-date_filed']

    def __str__(self):
        return f"Claim #{self.id} - {self.policy.policy_number}"

    @property
    def is_editable(self):
        return self.status in self.EDITABLE


class ClaimStep(models.Model):
    """One step of the claim process for a product type."""
    product_type = models.CharField(max_length=50, db_index=True)
    step_number = models.IntegerField()
    description = models.TextField()

    class Meta:
        ordering = ['product_type', 'step_number']

    def __str__(self):
        return f"{self.product_type} - Step {self.step_number}"


class DocumentRequirement(models.Model):
    """A document the customer must (or may) attach for a product type."""
    product_type = models.CharField(max_length=20, choices=InsuranceProduct.POLICY_TYPE_CHOICES)
    code = models.SlugField(max_length=40)
    name = models.CharField(max_length=120)
    help_text = models.CharField(max_length=250, blank=True)
    translations = models.JSONField(default=dict, blank=True, help_text='Names by language, e.g. {"hi": "..."}')
    is_mandatory = models.BooleanField(default=True)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['product_type', 'order']
        constraints = [
            models.UniqueConstraint(fields=['product_type', 'code'], name='unique_requirement_per_type'),
        ]

    def __str__(self):
        return f"{self.product_type}: {self.name}"

    def label(self, language):
        return self.translations.get(language) or self.name


class ClaimDocument(models.Model):
    """File bytes live in the database because serverless disks do not last."""
    class Check(models.TextChoices):
        NOT_CHECKED = 'NOT_CHECKED', 'Received'
        OK = 'OK', 'Looks fine'
        PROBLEM = 'PROBLEM', 'Please check'

    claim = models.ForeignKey(Claim, on_delete=models.CASCADE, related_name='documents')
    requirement = models.ForeignKey(DocumentRequirement, on_delete=models.PROTECT, related_name='documents')
    file_name = models.CharField(max_length=200)
    content_type = models.CharField(max_length=60)
    size = models.PositiveIntegerField()
    data = models.BinaryField()
    check_status = models.CharField(max_length=20, choices=Check.choices, default=Check.NOT_CHECKED)
    check_note = models.CharField(max_length=300, blank=True)
    facts = models.JSONField(null=True, blank=True)  # what was read from it, with consent
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['uploaded_at']

    def __str__(self):
        return f"{self.file_name} ({self.requirement.code})"


class ClaimAssessment(models.Model):
    """A first opinion by rules and a language model. Advice only: a person approves or rejects the claim."""
    class Verdict(models.TextChoices):
        PAYABLE = 'PAYABLE', 'Likely payable'
        NOT_PAYABLE = 'NOT_PAYABLE', 'Likely not payable'
        MORE_INFO = 'MORE_INFO', 'More needed'
        PERSON = 'PERSON', 'Needs a person'

    claim = models.ForeignKey(Claim, on_delete=models.CASCADE, related_name='assessments')
    verdict = models.CharField(max_length=20, choices=Verdict.choices)
    estimate = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True, help_text="Up to this amount")
    checks = models.JSONField(default=list)
    clauses = models.JSONField(default=list)
    missing = models.JSONField(default=list)
    summary = models.TextField(blank=True)
    language = models.CharField(max_length=5, default='en')
    complete = models.BooleanField(default=True, help_text="False when the language model was not available")
    fingerprint = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-id']

    def __str__(self):
        return f"{self.get_verdict_display()} (claim {self.claim_id})"
