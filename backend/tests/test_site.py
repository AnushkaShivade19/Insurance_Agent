import tempfile
from collections import Counter
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.urls import get_resolver, reverse

from accounts.models import Agent, Profile
from insurance.models import FAQ, AgentRequest, Article, InsuranceProduct, Policy, ProductTranslation
from knowledge.models import KnowledgeChunk
from speech.services import Audio
from tests.helpers import make_policy, make_product, make_user


class ApiCase(TestCase):
    def setUp(self):
        cache.clear()

    def post(self, name, data=None, *args):
        return self.client.post(reverse(name, args=args), data or {}, content_type='application/json')

    def patch(self, name, data):
        return self.client.patch(reverse(name), data, content_type='application/json')


class AppShellTests(TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dist = Path(folder.name)

    def test_react_answers_every_page_address(self):
        (self.dist / 'index.html').write_text('<div id="root"></div>', encoding='utf-8')
        with override_settings(FRONTEND_DIST=self.dist):
            for path in ('/', '/products/1', '/claims/new', '/anything/at/all'):
                response = self.client.get(path)
                self.assertContains(response, 'id="root"')
            self.assertIn('no-store', response['Cache-Control'])
            self.assertIn("frame-ancestors 'none'", response['Content-Security-Policy'])
            self.assertIn('csrftoken', response.cookies)

    def test_a_missing_build_explains_itself(self):
        with override_settings(FRONTEND_DIST=self.dist):
            self.assertContains(self.client.get('/'), 'npm run build', status_code=503)

    def test_unknown_api_path_is_json(self):
        response = self.client.get('/api/nope/')
        self.assertEqual((response.status_code, response.json()), (404, {'error': 'Not found'}))

    def test_old_addresses_lead_to_the_new_pages(self):
        for old, new in (('/chatbot/?context=x', '/sakhi?context=x'), ('/claims/file/', '/claims/new'), ('/claims/detail/7/', '/claims/7'),
                         ('/products/product/3/', '/products/3'), ('/accounts/login/?next=/x', '/me?next=/x'), ('/accounts/dashboard/', '/me')):
            self.assertEqual(self.client.get(old).url, new)

    def test_our_url_names_are_unique(self):
        names = Counter()

        def walk(patterns):
            for pattern in patterns:
                if hasattr(pattern, 'url_patterns'):
                    walk(pattern.url_patterns)
                elif pattern.name:
                    names[pattern.name] += 1
        walk(next(p for p in get_resolver().url_patterns if str(p.pattern) == 'api/').url_patterns)
        self.assertEqual([n for n, count in names.items() if count > 1], [])


class SecurityTests(ApiCase):
    def test_csrf_is_enforced_for_guests_and_users(self):
        client = Client(enforce_csrf_checks=True)
        names = ('login', 'register', 'logout', 'set_language', 'chat_message', 'chat_reset', 'speech_synthesize', 'speech_transcribe')
        for name in names:
            self.assertEqual(client.post(reverse(name), '{}', content_type='application/json').status_code, 403, name)
        client.force_login(make_user())
        self.assertEqual(client.post(reverse('claims'), '{}', content_type='application/json').status_code, 403)
        client.get(reverse('config'))
        token = client.cookies['csrftoken'].value
        response = client.post(reverse('set_language'), '{"language": "hi"}', content_type='application/json', headers={'X-CSRFToken': token})
        self.assertEqual(response.status_code, 200)

    def test_private_endpoints_need_login(self):
        for name in ('dashboard', 'claims', 'claimable_policies'):
            self.assertEqual(self.client.get(reverse(name)).status_code, 401, name)
        self.assertEqual(self.patch('profile', {}).status_code, 401)
        self.assertEqual(self.post('buy_policy', {}, 1).status_code, 401)

    def test_identity_numbers_never_reach_the_browser(self):
        user = make_user()
        Profile.objects.filter(user=user).update(aadhar_number='123412341234', pan_number='ABCDE1234F')
        self.client.force_login(user)
        for name in ('me', 'dashboard'):
            body = self.client.get(reverse(name)).content.decode()
            self.assertNotIn('123412341234', body)
            self.assertNotIn('ABCDE1234F', body)


class AccountTests(ApiCase):
    DATA = {'username': 'asha', 'email': 'a@example.com', 'first_name': 'Asha', 'password': 'fasal-bima-2026'}

    def test_guest_and_config(self):
        self.assertIsNone(self.client.get(reverse('me')).json()['user'])
        config = self.client.get(reverse('config')).json()
        self.assertEqual(len(config['languages']), 23)
        self.assertFalse(config['google_login'])

    def test_register_signs_in_and_makes_one_profile(self):
        response = self.post('register', self.DATA)
        self.assertEqual(response.status_code, 201)
        self.assertNotIn('password', response.json()['user'])
        user = User.objects.get()
        self.assertTrue(user.check_password('fasal-bima-2026'))
        self.assertFalse(user.is_staff)
        self.assertEqual(Profile.objects.filter(user=user).count(), 1)
        self.assertEqual(self.client.get(reverse('me')).json()['user']['username'], 'asha')

    def test_register_cannot_grant_staff_rights(self):
        self.post('register', {**self.DATA, 'is_staff': True, 'is_superuser': True})
        self.assertFalse(User.objects.filter(is_staff=True).exists())

    def test_register_errors_name_the_field(self):
        make_user('taken')
        for change, field in (({'password': '12345678'}, 'password'), ({'username': 'taken'}, 'username'),
                              ({'email': 'TAKEN@example.com'}, 'email'), ({'email': ''}, 'email')):
            response = self.post('register', {**self.DATA, **change})
            self.assertEqual(response.status_code, 400)
            self.assertIn(field, response.json()['fields'])

    def test_login_with_username_or_email_and_logout(self):
        make_user()
        for name in ('asha', 'ASHA@example.com'):
            self.assertEqual(self.post('login', {'username': name, 'password': 'pass-12345-x'}).status_code, 200)
            self.assertEqual(self.post('logout').json(), {'user': None})
        self.assertEqual(self.post('login', {'username': 'asha', 'password': 'wrong'}).status_code, 400)
        self.assertIsNone(self.client.get(reverse('me')).json()['user'])

    def test_login_attempts_are_limited(self):
        with patch('core.ratelimit.time.time', return_value=1_000_000):  # never across a minute boundary
            codes = [self.post('login', {'username': 'x', 'password': 'y'}).status_code for _ in range(12)]
        self.assertEqual(codes[-1], 429)

    def test_profile(self):
        user = make_user()
        self.client.force_login(user)
        self.assertEqual(self.patch('profile', {'phone_number': '+91 98765 43210', 'date_of_birth': None}).status_code, 200)
        user.profile.refresh_from_db()
        self.assertEqual(user.profile.phone_number, '9876543210')
        self.assertIn('phone_number', self.patch('profile', {'phone_number': '12'}).json()['fields'])
        self.assertIn('pincode', self.patch('profile', {'pincode': '12'}).json()['fields'])
        self.patch('profile', {'is_kyc_verified': True})
        user.profile.refresh_from_db()
        self.assertFalse(user.profile.is_kyc_verified)

    def test_dashboard_uses_a_fixed_number_of_queries(self):
        user, product = make_user(), make_product('CROP')
        Agent.objects.create(name='S', location='Pune', languages='Hindi', phone_number='1')
        self.client.force_login(user)
        make_policy(user, product, 'P1')
        with self.assertNumQueries(7):
            self.assertContains(self.client.get(reverse('dashboard')), 'P1')
        for n in range(2, 8):
            make_policy(user, product, f'P{n}')
        with self.assertNumQueries(7):
            body = self.client.get(reverse('dashboard')).json()
        self.assertEqual((body['active_count'], body['total_coverage']), (7, 700000))

    def test_staff_pages(self):
        self.client.force_login(make_user('boss', is_staff=True, is_superuser=True))
        for url in ('/admin/', '/admin/apps/', '/admin/claims/claim/', '/admin/insurance/insuranceproduct/',
                    '/admin/claims/documentrequirement/', '/admin/knowledge/knowledgechunk/', '/admin/chatbot/conversation/'):
            self.assertEqual(self.client.get(url).status_code, 200, url)


class ProductTests(ApiCase):
    def setUp(self):
        super().setUp()
        self.product = make_product('CROP')
        self.user = make_user()

    def test_list_filter_and_translation(self):
        make_product('LIFE')
        make_product('VEHICLE', is_active=False)
        ProductTranslation.objects.create(product=self.product, language='hi', translated_description='फसल', translated_key_features='एक\nदो')
        self.assertEqual(len(self.client.get(reverse('products')).json()), 2)
        crop = self.client.get(reverse('products'), {'category': 'CROP', 'lang': 'hi'}).json()[0]
        self.assertEqual((crop['description'], crop['features']), ('फसल', ['एक', 'दो']))
        url = reverse('product_detail', args=[self.product.pk])
        self.assertEqual(self.client.get(url, {'lang': 'ta'}).json()['description'], 'Covers crop loss.')
        self.assertEqual(self.client.get(reverse('product_detail', args=[999])).status_code, 404)

    def test_list_does_not_query_per_product(self):
        for n in range(6):
            make_product('LIFE', name=f'L{n}')
        with self.assertNumQueries(2):
            self.client.get(reverse('products'), {'lang': 'hi'})

    def test_buying_creates_a_pending_policy(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse('buy_policy', args=[self.product.pk])).status_code, 405)
        self.assertEqual(self.post('buy_policy', {}, self.product.pk).status_code, 201)
        policy = Policy.objects.get()
        self.assertEqual((policy.status, policy.sum_assured), ('PENDING_APPROVAL', self.product.coverage_amount))

    def test_callback_checks_the_phone(self):
        self.client.force_login(self.user)
        self.assertEqual(self.post('talk_to_agent', {'phone': '12'}, self.product.pk).status_code, 400)
        self.assertEqual(self.post('talk_to_agent', {'phone': '+91 98765 43210'}, self.product.pk).status_code, 201)
        self.assertEqual(AgentRequest.objects.get().phone_number, '919876543210')

    def test_audio_prefers_curated_translation(self):
        ProductTranslation.objects.create(product=self.product, language='hi', translated_description='फसल', translated_key_features='x')
        url = reverse('product_audio', args=[self.product.pk])
        with patch('speech.services.synthesize', return_value=Audio(b'a', 'audio/mpeg', 'x')) as speak, \
                patch('speech.services.translate', return_value='பயிர்') as translate:
            self.assertEqual(self.client.get(url, {'lang': 'hi'}).content, b'a')
            speak.assert_called_with('फसल', 'hi')
            translate.assert_not_called()
            self.client.get(url, {'lang': 'ta'})
            speak.assert_called_with('பயிர்', 'ta')
            translate.return_value = None  # no translator: English text in an English voice
            self.client.get(url, {'lang': 'te'})
            self.assertEqual(speak.call_args.args[1], 'en')

    def test_agents_and_knowledge(self):
        for name, city, languages in (('A', 'Pune', 'Marathi'), ('B', 'Mysuru', 'Kannada')):
            Agent.objects.create(name=name, location=city, languages=languages, phone_number='1', state='X')
        Agent.objects.create(name='C', location='Pune', languages='Marathi', phone_number='1', is_verified=False)
        found = self.client.get(reverse('agent_list'), {'city': 'pune', 'language': 'Marathi', 'sort': 'experience'}).json()
        self.assertEqual([a['name'] for a in found['agents']], ['A'])
        self.assertEqual((found['states'], found['agents'][0]['photo']), (['X'], ''))
        FAQ.objects.create(question='Q', answer='A')
        Article.objects.create(title='T', content='C', featured_image='a.jpg')
        body = self.client.get(reverse('knowledge_hub')).json()
        self.assertEqual((body['faqs'][0]['question'], body['articles'][0]['image']), ('Q', '/media/a.jpg'))


class CommandTests(TestCase):
    def test_seed_is_repeatable_and_deletes_nothing(self):
        user = make_user('keep')
        for _ in range(2):
            call_command('seed_data', stdout=StringIO())
        self.assertTrue(User.objects.filter(pk=user.pk).exists())
        self.assertEqual((InsuranceProduct.objects.count(), FAQ.objects.count()), (5, 6))

    def test_ingest_command(self):
        call_command('seed_data', stdout=StringIO())
        with patch('knowledge.embeddings.available', return_value=False):
            call_command('ingest_knowledge', stdout=StringIO())
        self.assertEqual(KnowledgeChunk.objects.count(), 5 + 6 + 6)
