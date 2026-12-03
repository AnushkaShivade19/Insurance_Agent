import io
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from langchain_core.runnables import RunnableLambda
from PIL import Image

from assessment import engine as assess
from chatbot.agent.tools import ToolContext, build_tools
from claims import rules, services
from claims.models import Claim, ClaimAssessment, ClaimDocument, DocumentRequirement
from insurance.models import PolicyDocument
from knowledge import retriever
from knowledge.models import KnowledgeChunk
from tests.helpers import make_policy, make_product, make_user

COVERS = 'The Company shall pay for the death of the insured animal caused by diseases contracted during the period of this policy.'
EXCLUDES = 'The Company shall not pay for theft or clandestine sale of the insured animal under any circumstances whatsoever.'
Verdict = ClaimAssessment.Verdict


def jpeg():
    out = io.BytesIO()
    Image.new('RGB', (40, 40), 'white').save(out, 'JPEG')
    return out.getvalue()


def facts(**extra):
    return {'is_expected': True, 'is_readable': True, 'person_name': 'Asha Patil', 'incident_date': '', 'amount': 0, 'cause': 'fever',
            'reference': '', 'note': '', **extra}


class Model:
    """Stands in for every model: returns the prepared answer for the schema that is asked for."""
    def __init__(self, coverage=None, document=None):
        self.coverage, self.document, self.seen = coverage, document, []

    def with_structured_output(self, schema):
        def answer(messages):
            self.seen.append((schema.__name__, messages))
            value = self.coverage if schema is assess.Coverage else self.document
            if isinstance(value, Exception):
                raise value
            return schema(**value)
        return RunnableLambda(answer)


def opinion(covered='yes', quote=COVERS, effect='covers', kind='disease', passage=None, **extra):
    return {'cause_kind': kind, 'covered': covered, 'summary': 'The wording includes this.',
            'clauses': [{'passage': passage or 1, 'quote': quote, 'effect': effect}], **extra}


@override_settings(LLM_KEYS={'groq': 'k'})
class AssessCase(TestCase):
    def setUp(self):
        cache.clear()
        retriever._corpus = None
        self.addCleanup(setattr, retriever, '_corpus', None)
        patcher = patch('knowledge.embeddings.available', return_value=False)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.user = make_user(first_name='Asha', last_name='Patil')
        wording = PolicyDocument.objects.create(slug='cattle', title='Cattle', insurer='Acme', product_type='LIVESTOCK', kind='wordings',
                                                source_url='https://acme.example/c.pdf', sha256='x' * 64)
        for index, text in enumerate((COVERS, EXCLUDES)):
            KnowledgeChunk.objects.create(source_type='policy', source_id='cattle', chunk_index=index, title='Acme: Cattle', text=text,
                                          page=index + 1, product_type='LIVESTOCK', url=f'https://acme.example/c.pdf#page={index + 1}', content_hash='h')
        self.product = make_product('LIVESTOCK', wording=wording, claim_terms={'disease_waiting_days': 15, 'report_within_hours': 72})
        self.policy = make_policy(self.user, self.product)
        self.claim = services.save_draft(self.user, 'BS-1', incident_date=timezone.localdate() - timedelta(days=1), amount=40000,
                                         description='My buffalo died of disease and fever')
        self.client.force_login(self.user)

    def upload(self, consent=True, **extra):
        for requirement in DocumentRequirement.objects.filter(product_type='LIVESTOCK', is_mandatory=True):
            services.add_document(self.claim, requirement.code, SimpleUploadedFile('a.jpg', jpeg(), 'image/jpeg'))
        if consent:
            assess.give_consent(self.claim)

    def run_with(self, coverage, document=None, claim=None):
        self.model = Model(coverage, document or facts())
        with patch.multiple('core.llm', judge_llm=lambda: self.model, vision_llm=lambda: self.model, router_llm=lambda: self.model):
            return assess.assess(claim or self.claim, 'en')

    def status(self, result, code):
        return next((c['status'] for c in result.checks if c['code'] == code), None)


class VerdictTests(AssessCase):
    def test_everything_in_order(self):
        self.upload()
        result = self.run_with(opinion())
        self.assertEqual(result.verdict, Verdict.PAYABLE, result.checks)
        self.assertEqual(result.estimate, 40000)
        self.assertEqual((result.clauses[0]['page'], result.clauses[0]['effect']), (1, 'covers'))

    def test_missing_documents(self):
        result = self.run_with(opinion())
        self.assertEqual(result.verdict, Verdict.MORE_INFO)
        self.assertTrue(result.missing)

    def test_excluded_cause(self):
        self.upload()
        result = self.run_with(opinion('no', EXCLUDES, 'excludes', 'theft', 2))
        result_page = {c['effect']: c['page'] for c in result.clauses}
        self.assertIn(result.verdict, (Verdict.NOT_PAYABLE, Verdict.PERSON))
        if result_page:
            self.assertEqual(result.verdict, Verdict.NOT_PAYABLE)

    def test_an_invented_clause_decides_nothing(self):
        self.upload()
        for quote in ('The Company shall pay double for every buffalo that has a name', 'shall pay'):
            result = self.run_with(opinion(quote=quote), claim=self._again())
            self.assertEqual((result.verdict, result.clauses), (Verdict.PERSON, []))
        result = self.run_with(opinion('no', 'Claims from Pune are never paid by the company', 'excludes'), claim=self._again())
        self.assertEqual(result.verdict, Verdict.PERSON)
        self.assertEqual(self.run_with(opinion(passage=9), claim=self._again()).clauses, [])

    def _again(self):
        self.claim.description += ' x'
        self.claim.save()
        return self.claim

    def test_waiting_period_and_renewal(self):
        self.upload()
        self.policy.start_date = timezone.localdate() - timedelta(days=5)
        self.policy.save()
        self.claim.refresh_from_db()
        self.assertEqual(self.run_with(opinion(kind='accident')).verdict, Verdict.PAYABLE)  # only diseases wait
        result = self.run_with(opinion(), claim=self._again())
        self.assertEqual((result.verdict, self.status(result, 'waiting_period')), (Verdict.NOT_PAYABLE, 'fail'))
        make_policy(self.user, self.product, 'BS-0', start_date=self.policy.start_date - timedelta(days=366), expiry_date=self.policy.start_date - timedelta(days=1))
        self.assertIsNone(self.status(self.run_with(opinion(), claim=self._again()), 'waiting_period'))

    def test_documents_that_do_not_match_go_to_a_person(self):
        for change, code in (({'person_name': 'Ravi Kumar'}, 'same_person'), ({'incident_date': '2020-01-01'}, 'same_date'),
                             ({'amount': 9000}, 'amount_supported'), ({'is_readable': False}, 'documents_clear'),
                             ({'is_expected': False}, 'documents_clear')):
            ClaimDocument.objects.all().delete()
            self.upload()
            result = self.run_with(opinion(), facts(**change), self._again())
            self.assertEqual((result.verdict, self.status(result, code)), (Verdict.PERSON, 'ask'), change)

    def test_a_name_in_another_script_is_not_called_different(self):
        self.upload()
        self.assertIsNone(self.status(self.run_with(opinion(), facts(person_name='आशा पाटील')), 'same_person'))

    def test_late_report_second_claim_and_cover_left(self):
        self.upload()
        Claim.objects.create(policy=self.policy, status='FILED', claim_amount=70000, incident_date=self.claim.incident_date)
        Claim.objects.filter(pk=self.claim.pk).update(incident_date=timezone.localdate() - timedelta(days=6))
        self.claim.refresh_from_db()
        result = self.run_with(opinion())
        self.assertEqual((result.verdict, self.status(result, 'cover_left'), self.status(result, 'reported_in_time')), (Verdict.PERSON, 'ask', 'ask'))
        Claim.objects.filter(status='FILED').update(incident_date=timezone.localdate() - timedelta(days=6))
        self.assertEqual(self.status(self.run_with(opinion(), claim=self._again()), 'not_duplicate'), 'ask')

    def test_policy_changed_after_the_draft(self):
        self.upload()
        self.policy.expiry_date = timezone.localdate() - timedelta(days=10)
        self.policy.save()
        self.claim.refresh_from_db()
        result = self.run_with(opinion())
        self.assertEqual((result.verdict, self.status(result, 'in_force')), (Verdict.NOT_PAYABLE, 'fail'))

    def test_no_wording_means_a_person(self):
        self.upload()
        self.product.wording = None
        self.product.save()
        self.claim.refresh_from_db()
        self.assertEqual(self.run_with(opinion()).verdict, Verdict.PERSON)
        self.assertEqual([name for name, _ in self.model.seen if name == 'Coverage'], [])

    def test_only_this_policys_wording_is_read(self):
        KnowledgeChunk.objects.create(source_type='policy', source_id='other', title='Other', text=COVERS.replace('Company', 'Rival'), page=1,
                                      product_type='LIVESTOCK', content_hash='h')
        self.assertEqual({p.metadata['slug'] for p in assess.find_passages(self.claim, [])}, {'cattle'})


class ConsentTests(AssessCase):
    def test_documents_are_never_sent_without_consent(self):
        self.upload(consent=False)
        result = self.run_with(opinion())
        self.assertEqual([name for name, _ in self.model.seen], ['Coverage'])
        self.assertEqual((result.verdict, self.status(result, 'documents_read')), (Verdict.PERSON, 'ask'))

    def test_consent_comes_from_the_customer_only(self):
        tools = {t.name: t for t in build_tools(ToolContext(user=self.user), 'CLAIM')}
        with patch('assessment.engine.assess', wraps=lambda claim, language: ClaimAssessment.objects.create(claim=claim, verdict='PERSON', fingerprint='x')):
            tools['assess_claim'].invoke({'claim_id': self.claim.pk})
            self.claim.refresh_from_db()
            self.assertIsNone(self.claim.ai_consent_at)
            url = reverse('claim_assessment', args=[self.claim.pk])
            for body in ({}, {'consent': False}, {'consent': 'yes'}):
                self.client.post(url, body, content_type='application/json')
                self.claim.refresh_from_db()
                self.assertIsNone(self.claim.ai_consent_at)
            response = self.client.post(url, {'consent': True}, content_type='application/json')
        self.assertTrue(response.json()['checklist']['ai_consent'])

    def test_the_copy_that_is_sent_is_small_and_has_no_camera_data(self):
        out = io.BytesIO()
        exif = Image.Exif()
        exif[0x010F] = 'SecretCamera'
        Image.new('RGB', (4000, 3000), 'white').save(out, 'JPEG', exif=exif)
        copy = assess._small_jpeg(out.getvalue())
        self.assertNotIn(b'SecretCamera', copy)
        self.assertLessEqual(max(Image.open(io.BytesIO(copy)).size), assess.MAX_IMAGE_SIDE)

    def test_a_failed_reading_keeps_the_claim_usable(self):
        self.upload()
        result = self.run_with(RuntimeError('busy'), RuntimeError('busy'))
        self.assertEqual((result.verdict, result.complete), (Verdict.PERSON, False))
        self.assertEqual(self.run_with(opinion()).complete, True)  # tried again, not reused


class FlowTests(AssessCase):
    def test_it_is_reused_until_the_claim_changes(self):
        self.upload()
        first = self.run_with(opinion())
        self.assertEqual(self.run_with(opinion()).pk, first.pk)
        self.assertEqual(self.model.seen, [])
        services.save_draft(self.user, claim_id=self.claim.pk, amount=30000)
        self.claim.refresh_from_db()
        self.assertNotEqual(self.run_with(opinion()).pk, first.pk)

    def test_other_customers_submitted_claims_and_limits(self):
        url = reverse('claim_assessment', args=[self.claim.pk])
        with override_settings(LLM_KEYS={}):
            self.assertEqual(self.client.post(url).json()['checklist']['assessment']['verdict'], Verdict.MORE_INFO)
            for _ in range(7):
                last = self.client.post(url)
            self.assertEqual(last.status_code, 429)
            Claim.objects.update(status='FILED')
            self.assertEqual(self.client.post(url).status_code, 400)
            self.client.force_login(make_user('ravi'))
            self.assertEqual(self.client.post(url).status_code, 404)
            self.client.logout()
            self.assertEqual(self.client.post(url).status_code, 401)

    def test_it_never_changes_the_status_of_a_claim(self):
        self.upload()
        self.run_with(opinion())
        self.claim.refresh_from_db()
        self.assertEqual(self.claim.status, 'DRAFT')

    def test_the_agent_gets_the_opinion_and_the_card(self):
        self.upload()
        ctx = ToolContext(user=self.user)
        self.model = Model(opinion(), facts())
        with patch.multiple('core.llm', judge_llm=lambda: self.model, vision_llm=lambda: self.model):
            text = {t.name: t for t in build_tools(ctx, 'CLAIM')}['assess_claim'].invoke({'claim_id': self.claim.pk})
        self.assertIn('Likely payable', text)
        self.assertEqual(ctx.cards[0]['data']['assessment']['verdict'], 'PAYABLE')
        other = {t.name: t for t in build_tools(ToolContext(user=make_user('ravi')), 'CLAIM')}
        self.assertIn('no such claim', other['assess_claim'].invoke({'claim_id': self.claim.pk}))

    def test_staff_see_it_and_must_explain_a_rejection(self):
        self.upload()
        self.run_with(opinion())
        self.client.force_login(User.objects.create_superuser('boss', 'b@example.com', 'x'))
        url = reverse('admin:claims_claim_change', args=[self.claim.pk])
        page = self.client.get(url)
        self.assertContains(page, 'Likely payable')
        self.assertContains(page, 'shall pay for the death')
        self.assertContains(self.client.get(reverse('admin:claims_claim_changelist')), 'Likely payable')
        form = {'policy': self.policy.pk, 'status': 'REJECTED', 'claim_amount': '40000', 'description': 'x', 'admin_note': ''}
        for prefix in ('assessments', 'documents'):
            form |= {f'{prefix}-TOTAL_FORMS': 0, f'{prefix}-INITIAL_FORMS': 0}
        self.assertContains(self.client.post(url, form), 'name the policy term')
        self.claim.refresh_from_db()
        self.assertEqual(self.claim.status, 'DRAFT')

    def test_lapsed_policy_goes_to_a_person(self):
        self.policy.status = 'LAPSED'
        self.policy.save()
        self.claim.refresh_from_db()
        self.assertIn('ask', [c.status for c in rules.policy_checks(self.claim) if c.code == 'in_force'])
