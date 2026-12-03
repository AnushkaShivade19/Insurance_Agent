from datetime import timedelta
from unittest.mock import patch

from django.core import mail
from django.contrib.auth.models import Group
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from claims import services
from claims.models import Claim, ClaimDocument, ClaimStep, DocumentRequirement
from claims.notifications import to_e164
from insurance.models import InsuranceProduct
from tests.helpers import JPEG, make_policy, make_product, make_user, photo


class ClaimCase(TestCase):
    def setUp(self):
        self.user = make_user()
        self.policy = make_policy(self.user, make_product('CROP'))
        self.client.force_login(self.user)
        self.day = timezone.localdate() - timedelta(days=3)

    def draft(self, **extra):
        return services.save_draft(self.user, **{
            'policy_number': 'BS-1', 'incident_date': self.day, 'amount': 5000,
            'description': 'Hail destroyed the field', **extra})

    def fill(self, claim):
        for requirement in DocumentRequirement.objects.filter(product_type='CROP', is_mandatory=True):
            services.add_document(claim, requirement.code, photo())


class CatalogTests(TestCase):
    def test_every_product_type_has_steps_and_documents(self):
        for kind, _ in InsuranceProduct.POLICY_TYPE_CHOICES:
            self.assertTrue(ClaimStep.objects.filter(product_type=kind).exists(), kind)
            self.assertTrue(DocumentRequirement.objects.filter(product_type=kind, is_mandatory=True).exists(), kind)

    def test_document_names_are_translated(self):
        names = [d['name'] for d in services.process_for('CROP', 'mr')['documents']]
        self.assertIn('ओळखपत्र', names)
        self.assertIn('Identity proof', [d['name'] for d in services.process_for('CROP', 'ta')['documents']])


class DraftTests(ClaimCase):
    def test_second_message_updates_the_same_draft(self):
        first = services.save_draft(self.user, policy_number='bs-1', description='Hail destroyed the field')
        second = self.draft()
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(second.claim_amount, 5000)

    def test_rules(self):
        for bad in ({'incident_date': timezone.localdate() + timedelta(days=1)},
                    {'incident_date': self.policy.start_date - timedelta(days=1)},
                    {'incident_date': 'yesterday'}, {'amount': 0}, {'amount': -5}, {'amount': 'NaN'},
                    {'amount': 'lots'}, {'amount': 100001}, {'policy_number': 'NOPE'}):
            with self.assertRaises(services.ClaimError, msg=bad):
                self.draft(**bad)
        self.assertEqual(Claim.objects.count(), 0)

    def test_unapproved_policy_cannot_be_claimed_on(self):
        self.policy.status = 'PENDING_APPROVAL'
        self.policy.save()
        with self.assertRaises(services.ClaimError):
            self.draft()

    def test_indian_number_format(self):
        self.assertEqual(self.draft(amount='₹50,000').claim_amount, 50000)


class DocumentTests(ClaimCase):
    def test_type_is_read_from_the_bytes(self):
        claim = self.draft()
        for data in (b'<html>', b'MZ\x90', b'RIFF0000WAVE'):
            with self.assertRaises(services.ClaimError):
                services.add_document(claim, 'id-proof', photo(data=data))
        self.assertEqual(services.add_document(claim, 'id-proof', photo('x.html', JPEG, 'text/html')).content_type, 'image/jpeg')
        self.assertEqual(services.add_document(claim, 'id-proof', photo(data=b'%PDF-1.7 x')).content_type, 'application/pdf')

    @override_settings(CLAIM_DOCUMENT_MAX_BYTES=10)
    def test_size_limit(self):
        with self.assertRaises(services.ClaimError):
            services.add_document(self.draft(), 'id-proof', photo())

    def test_wrong_document_and_too_many(self):
        claim = self.draft()
        with self.assertRaises(services.ClaimError):
            services.add_document(claim, 'rc-book', photo())
        for _ in range(services.MAX_FILES_PER_REQUIREMENT):
            services.add_document(claim, 'id-proof', photo())
        with self.assertRaises(services.ClaimError):
            services.add_document(claim, 'id-proof', photo())

    def test_file_is_stored_and_served_only_to_owner_and_claims_officers(self):
        document = services.add_document(self.draft(), 'id-proof', photo())
        url = reverse('claim_document', args=[document.pk])
        response = self.client.get(url)
        self.assertEqual(response.content, JPEG)
        self.assertEqual(response['Cache-Control'], 'private, no-store')
        self.assertIn('sandbox', response['Content-Security-Policy'])
        self.client.force_login(make_user('ravi'))
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.delete(url).status_code, 404)
        self.client.force_login(make_user('staff', is_staff=True))
        self.assertEqual(self.client.get(url).status_code, 404)  # being staff is not enough: it takes the role
        officer = make_user('officer')
        officer.groups.add(Group.objects.get_or_create(name='claims_officer')[0])
        self.client.force_login(officer)
        self.assertEqual(self.client.get(url).status_code, 200)
        self.client.logout()
        self.assertEqual(self.client.get(url).status_code, 401)


class SubmitTests(ClaimCase):
    def test_incomplete_claim_is_refused(self):
        claim = self.draft()
        with self.assertRaisesMessage(services.ClaimError, 'Land record'):
            services.submit(claim)

    def test_submit_once_then_locked(self):
        claim = self.draft()
        self.fill(claim)
        with self.captureOnCommitCallbacks(execute=True):
            claim = services.submit(claim)
        self.assertEqual(claim.status, 'FILED')
        self.assertIsNotNone(claim.submitted_at)
        self.assertEqual(len(mail.outbox), 1)
        with self.assertRaises(services.ClaimError):
            services.submit(claim)
        with self.assertRaises(services.ClaimError):
            services.add_document(claim, 'id-proof', photo())
        with self.assertRaises(services.ClaimError):
            services.save_draft(self.user, claim_id=claim.pk, amount=10)
        document = claim.documents.first()
        self.assertEqual(self.client.delete(reverse('claim_document', args=[document.pk])).status_code, 400)
        self.assertTrue(ClaimDocument.objects.filter(pk=document.pk).exists())

    def test_failed_notification_does_not_undo_the_claim(self):
        claim = self.draft()
        self.fill(claim)
        with patch('claims.notifications.send_mail', side_effect=OSError), self.captureOnCommitCallbacks(execute=True):
            services.submit(claim)
        claim.refresh_from_db()
        self.assertEqual(claim.status, 'FILED')

    def test_team_can_reopen_for_more_documents(self):
        claim = self.draft()
        claim.status = 'MORE_INFO'
        claim.save()
        self.fill(claim)
        self.assertTrue(services.checklist(claim)['ready'])


class ApiTests(ClaimCase):
    def post(self, name, data=None, *args):
        return self.client.post(reverse(name, args=args), data or {}, content_type='application/json')

    def new(self, **extra):
        return self.post('claims', {'policy_number': 'BS-1', 'incident_date': self.day.isoformat(), 'amount': 5000,
                                    'description': 'Hail destroyed the field', **extra})

    def test_create_read_edit_and_list(self):
        response = self.new()
        self.assertEqual(response.status_code, 201)
        pk = response.json()['checklist']['claim_id']
        url = reverse('claim_detail', args=[pk])
        self.assertIn('Land record', response.json()['checklist']['missing_documents'])
        self.assertIn('ओळखपत्र', self.client.get(url, {'lang': 'mr'}).json()['checklist']['missing_documents'])
        edited = self.client.patch(url, {'amount': 6000}, content_type='application/json').json()
        self.assertEqual(edited['checklist']['amount'], '6000.00')
        self.assertEqual(edited['description'], 'Hail destroyed the field')
        self.assertEqual(self.client.get(reverse('claims')).json()[0]['claim_amount'], 6000)

    def test_rule_and_shape_errors(self):
        self.assertIn('cannot be more than your cover', self.new(amount=999999).json()['error'])
        self.assertIn('incident_date', self.new(incident_date='soon').json()['fields'])
        self.assertIn('description', self.new(description='short').json()['fields'])
        self.assertEqual(self.new(policy_number='NOPE').status_code, 400)
        self.assertFalse(Claim.objects.exists())

    def test_edit_cannot_move_a_claim_to_another_policy(self):
        other = make_policy(self.user, make_product('LIFE'), 'BS-2')
        claim = self.draft()
        self.client.patch(reverse('claim_detail', args=[claim.pk]), {'policy_number': other.policy_number}, content_type='application/json')
        claim.refresh_from_db()
        self.assertEqual(claim.policy, self.policy)

    def test_a_refused_change_still_returns_the_claim(self):
        claim = self.draft()
        for response in (self.post('claim_submit', {}, claim.pk), self.client.post(reverse('claim_upload', args=[claim.pk]), {'code': 'id-proof'})):
            self.assertEqual(response.status_code, 400)
            self.assertEqual(response.json()['checklist']['claim_id'], claim.pk)
            self.assertTrue(response.json()['error'])

    def test_upload_and_delete(self):
        claim = self.draft()
        response = self.client.post(reverse('claim_upload', args=[claim.pk]), {'code': 'id-proof', 'file': photo()})
        self.assertEqual(response.status_code, 201)
        file = next(d for d in response.json()['checklist']['documents'] if d['code'] == 'id-proof')['files'][0]
        self.assertEqual(self.client.delete(file['url']).status_code, 200)
        self.assertFalse(ClaimDocument.objects.exists())

    def test_other_customers_claim_is_not_found(self):
        claim = self.draft()
        self.client.force_login(make_user('ravi'))
        self.assertEqual(self.client.get(reverse('claim_detail', args=[claim.pk])).status_code, 404)
        for name in ('claim_upload', 'claim_submit'):
            self.assertEqual(self.post(name, {}, claim.pk).status_code in (404, 415), True, name)
        self.assertEqual(self.client.patch(reverse('claim_detail', args=[claim.pk]), {'amount': 1}, content_type='application/json').status_code, 404)

    def test_guide_is_public(self):
        self.client.logout()
        self.assertTrue(self.client.get(reverse('claim_guide', args=['CROP'])).json()['steps'])
        self.assertEqual(self.client.get(reverse('claim_guide', args=['NOPE'])).status_code, 404)

    def test_phone_format(self):
        self.assertEqual(to_e164('98765 43210'), '+919876543210')
        self.assertEqual(to_e164('+91 9876543210'), '+919876543210')
        self.assertEqual(to_e164('123'), '')
