"""Renewing, changing the nominee and applying, by button and by voice. A change by voice needs a yes first."""
import json
from datetime import timedelta

from django.test import TestCase, override_settings
from django.utils import timezone

from chatbot.models import Message
from insurance import services
from insurance.models import Policy
from tests.helpers import FakeAgent, FakeRouter, call, fake_llm, make_policy, make_product, make_user



def nominee(**args):
    """A change_nominee call; the shared helper's own first argument is also called name."""
    from langchain_core.messages import AIMessage
    return AIMessage('', tool_calls=[{'name': 'change_nominee', 'args': args, 'id': 'call-nominee'}])


def ending_in(days):
    return {'start_date': timezone.localdate() - timedelta(days=365 - days), 'expiry_date': timezone.localdate() + timedelta(days=days)}


class RuleTests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.product = make_product()

    def test_renewal_opens_sixty_days_before_the_end(self):
        early = make_policy(self.user, self.product, **ending_in(200))
        with self.assertRaisesMessage(services.PolicyError, 'Renewal opens'):
            services.renew(self.user, early)
        due = make_policy(self.user, self.product, number='BS-2', **ending_in(20))
        renewal = services.renew(self.user, due)
        self.assertEqual((renewal.status, renewal.start_date), ('PENDING_APPROVAL', due.expiry_date + timedelta(days=1)))
        self.assertFalse(services.can_renew(due))
        with self.assertRaisesMessage(services.PolicyError, 'already asked'):
            services.renew(self.user, due)

    def test_nominee_is_checked(self):
        policy = make_policy(self.user, self.product)
        with self.assertRaises(services.PolicyError):
            services.change_nominee(self.user, policy, 'A', 'Son', 10)
        services.change_nominee(self.user, policy, '  Ravi   Kumar ', 'son', '12')
        policy.refresh_from_db()
        self.assertEqual((policy.nominee_name, policy.nominee_relation, policy.nominee_age), ('Ravi Kumar', 'Son', 12))

    def test_someone_elses_policy_is_refused(self):
        policy = make_policy(make_user('ravi'), self.product, **ending_in(10))
        with self.assertRaises(services.PolicyError):
            services.renew(self.user, policy)


class ApiTests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.product = make_product()
        self.client.force_login(self.user)

    def test_renew_and_nominee_by_button(self):
        policy = make_policy(self.user, self.product, **ending_in(15))
        mine = self.client.get(f'/api/policies/{policy.pk}/').json()
        self.assertEqual((mine['days_left'], mine['can_renew']), (15, True))
        self.assertEqual(self.client.post(f'/api/policies/{policy.pk}/renew/').status_code, 201)
        self.assertEqual(self.client.post(f'/api/policies/{policy.pk}/renew/').status_code, 400)
        changed = self.client.patch(f'/api/policies/{policy.pk}/', json.dumps({'nominee_name': 'Sita', 'nominee_relation': 'Daughter', 'nominee_age': 9}),
                                    content_type='application/json')
        self.assertEqual(changed.json()['nominee_name'], 'Sita')

    def test_cannot_touch_another_customers_policy(self):
        other = make_policy(make_user('ravi'), self.product, **ending_in(15))
        self.assertEqual(self.client.post(f'/api/policies/{other.pk}/renew/').status_code, 404)

    def test_applying_twice_is_refused(self):
        self.assertEqual(self.client.post(f'/api/products/{self.product.pk}/buy/').status_code, 201)
        self.assertEqual(self.client.post(f'/api/products/{self.product.pk}/buy/').status_code, 400)


@override_settings(LLM_KEYS={'groq': 'test-key'})
class VoiceTests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.product = make_product()
        self.policy = make_policy(self.user, self.product, **ending_in(10))
        self.client.force_login(self.user)

    def send(self, text):
        response = self.client.post('/api/chat/messages/', json.dumps({'message': text, 'language': 'en'}), content_type='application/json')
        return json.loads(b''.join(response.streaming_content).decode().splitlines()[-1])

    def test_renewal_waits_for_a_yes(self):
        agent = FakeAgent(call('renew_policy', product_type='CROP'), 'Renew Crop Plan for a year? Shall I go ahead?',
                          call('renew_policy', product_type='CROP', confirmed=True), 'Done. Our team will approve it.')
        with fake_llm(FakeRouter({'intent': 'POLICY'}, {'intent': 'POLICY'}), agent):
            self.send('renew my crop policy')
            self.assertEqual(Policy.objects.count(), 1)  # nothing yet
            self.assertIn('CONFIRM_FIRST', agent.seen[1][-1].content)
            self.assertEqual(Message.objects.filter(role='assistant').last().metadata['pending'], {'do': 'renew', 'policy': self.policy.pk})
            event = self.send('yes')
        self.assertEqual(Policy.objects.filter(status='PENDING_APPROVAL').count(), 1)
        self.assertIn('my_policies', [c['type'] for c in event['cards']])

    def test_a_yes_the_customer_never_gave_does_nothing(self):
        agent = FakeAgent(call('renew_policy', product_type='CROP', confirmed=True), 'Shall I go ahead?')
        with fake_llm(FakeRouter({'intent': 'POLICY'}), agent):
            self.send('renew my crop policy')
        self.assertEqual(Policy.objects.count(), 1)

    def test_a_yes_to_a_different_change_does_nothing(self):
        agent = FakeAgent(nominee(name='Ravi', relation='Son', age=12), 'Make Ravi the nominee?',
                          nominee(name='Mohan', relation='Son', age=12, confirmed=True), 'Shall I go ahead?')
        with fake_llm(FakeRouter({'intent': 'POLICY'}, {'intent': 'POLICY'}), agent):
            self.send('change my nominee to Ravi, my son, 12')
            self.send('yes, but make it Mohan instead')
        self.policy.refresh_from_db()
        self.assertEqual(self.policy.nominee_name, 'Pending')

    def test_haan_does_it_and_nahi_does_not(self):
        agent = FakeAgent(nominee(name='Sita', relation='Daughter', age=12), 'Make Sita the nominee? Shall I go ahead?',
                          nominee(name='Gita', relation='Daughter', age=9), 'Make Gita the nominee? Shall I go ahead?')
        with fake_llm(FakeRouter({'intent': 'POLICY'}, {'intent': 'POLICY'}), agent):
            self.send('make Sita, my daughter, 12, the nominee')
            done = self.send('हाँ')
            self.send('now make Gita, 9, the nominee')
            cancelled = self.send('नहीं')
        self.policy.refresh_from_db()
        self.assertEqual((self.policy.nominee_name, self.policy.nominee_age), ('Sita', 12))
        self.assertTrue(done['text'].startswith('Done.'))
        self.assertIn('my_policies', [c['type'] for c in done['cards']])
        self.assertIn('nothing was changed', cancelled['text'])
        self.assertNotIn('pending', Message.objects.filter(role='assistant').last().metadata)
