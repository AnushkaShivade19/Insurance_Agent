"""Keep the knowledge base in step with the admin."""
import logging

from django.conf import settings
from django.db import transaction
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from claims.models import ClaimStep, DocumentRequirement
from insurance.models import FAQ, Article, InsuranceProduct
from knowledge import ingest

logger = logging.getLogger(__name__)
EMBED_ON_SAVE = 5  # small, so saving in the admin stays quick


def _refresh(*sources):
    for source in sources:
        if source:
            ingest.sync_source(source)
    if not settings.TESTING:
        ingest.embed_missing(limit=EMBED_ON_SAVE)


def _later(function):
    def safely():
        try:
            function()
        except Exception:
            logger.exception("Knowledge base refresh failed")
    transaction.on_commit(safely)


@receiver(post_save, sender=InsuranceProduct)
def product_saved(sender, instance, raw=False, **kwargs):
    if raw:
        return
    if instance.is_active:
        _later(lambda: _refresh(ingest.product_source(instance), ingest.brochure_source(instance)))
    else:
        _later(lambda: [ingest.remove_source(kind, instance.pk) for kind in ("product", "brochure")])


@receiver(post_save, sender=FAQ)
@receiver(post_save, sender=Article)
def content_saved(sender, instance, raw=False, **kwargs):
    if raw:
        return
    kind, build = ("faq", ingest.faq_source) if sender is FAQ else ("article", ingest.article_source)
    if instance.is_active:
        _later(lambda: _refresh(build(instance)))
    else:
        _later(lambda: ingest.remove_source(kind, instance.pk))


@receiver(post_save, sender=ClaimStep)
@receiver(post_save, sender=DocumentRequirement)
@receiver(post_delete, sender=ClaimStep)
@receiver(post_delete, sender=DocumentRequirement)
def claim_guide_changed(sender, instance, raw=False, **kwargs):
    if not raw:
        _later(lambda: _refresh(ingest.claim_guide_source(instance.product_type)))


@receiver(post_delete, sender=InsuranceProduct)
@receiver(post_delete, sender=FAQ)
@receiver(post_delete, sender=Article)
def source_deleted(sender, instance, **kwargs):
    pk = instance.pk
    kinds = {InsuranceProduct: ("product", "brochure"), FAQ: ("faq",), Article: ("article",)}[sender]
    _later(lambda: [ingest.remove_source(kind, pk) for kind in kinds])
