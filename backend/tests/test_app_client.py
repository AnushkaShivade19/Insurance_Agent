import io
from importlib.util import find_spec
from unittest import skipUnless
import json
import math
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from rest_framework.authtoken.models import Token

from tests.helpers import FakeAgent, FakeRouter, fake_llm, make_user

APP = {'HTTP_X_BIMASAKHI_CLIENT': 'expo/1'}


def m4a(seconds=1.0):
    """A real AAC recording in an MP4 box, as a phone makes."""
    import array

    import av
    out = io.BytesIO()
    with av.open(out, 'w', format='mp4') as container:
        stream = container.add_stream('aac', rate=44100, layout='mono')
        samples = int(44100 * seconds)
        frame = av.AudioFrame(format='fltp', layout='mono', samples=samples)
        frame.planes[0].update(array.array('f', (0.3 * math.sin(2 * math.pi * 440 * n / 44100) for n in range(samples))).tobytes())
        frame.sample_rate = 44100
        for packet in stream.encode(frame):
            container.mux(packet)
        for packet in stream.encode(None):
            container.mux(packet)
    return out.getvalue()


class AppSignInTests(TestCase):
    def setUp(self):
        self.app = Client(enforce_csrf_checks=True, **APP)
        self.user = make_user()

    def post(self, client, path, body=None, **extra):
        return client.post(path, json.dumps(body or {}), content_type='application/json', **extra)

    def test_the_app_gets_a_token_and_no_session(self):
        response = self.post(self.app, '/api/v1/auth/login/', {'username': 'asha', 'password': 'pass-12345-x'})
        self.assertEqual(response.status_code, 200)
        token = response.json()['token']
        self.assertEqual(Token.objects.get(user=self.user).key, token)
        self.assertNotIn('sessionid', response.cookies)
        me = self.app.get('/api/v1/me/', HTTP_AUTHORIZATION=f'Token {token}').json()
        self.assertEqual(me['user']['username'], 'asha')
        self.assertIsNone(self.app.get('/api/v1/me/').json()['user'])

    def test_register_and_logout_ends_the_token(self):
        response = self.post(self.app, '/api/v1/auth/register/', {
            'username': 'meena', 'email': 'm@example.com', 'first_name': 'Meena', 'password': 'fasal-bima-2026'})
        token = response.json()['token']
        auth = {'HTTP_AUTHORIZATION': f'Token {token}'}
        self.assertEqual(self.post(self.app, '/api/v1/auth/logout/', **auth).status_code, 200)
        self.assertFalse(Token.objects.filter(key=token).exists())
        self.assertEqual(self.app.get('/api/v1/me/', **auth).status_code, 401)

    def test_a_wrong_token_is_refused_everywhere(self):
        for path in ('/api/v1/me/', '/api/v1/dashboard/', '/api/v1/chat/history/'):
            self.assertEqual(self.app.get(path, HTTP_AUTHORIZATION='Token nope').status_code, 401, path)

    def test_the_website_still_needs_csrf(self):
        web = Client(enforce_csrf_checks=True)
        self.assertEqual(self.post(web, '/api/auth/login/', {'username': 'asha', 'password': 'pass-12345-x'}).status_code, 403)
        # a token alone is not enough: without the app header the request is treated as a web request
        token = Token.objects.create(user=self.user).key
        self.assertIsNone(web.get('/api/me/', HTTP_AUTHORIZATION=f'Token {token}').json()['user'])

    @override_settings(LLM_KEYS={'groq': 'k'})
    def test_the_app_can_chat_and_claim_without_csrf(self):
        token = Token.objects.create(user=self.user).key
        with fake_llm(FakeRouter({'intent': 'GENERAL'}), FakeAgent('Hello from the app.')):
            response = self.post(self.app, '/api/v1/chat/messages/', {'message': 'hi', 'language': 'en'}, HTTP_AUTHORIZATION=f'Token {token}')
            body = b''.join(response.streaming_content).decode()  # the answer is made while it is read
        self.assertEqual(response.status_code, 200)
        self.assertIn('Hello from the app.', body)
        self.assertEqual(self.app.get('/api/v1/dashboard/', HTTP_AUTHORIZATION=f'Token {token}').status_code, 200)


@skipUnless(find_spec('av'), 'needs requirements-dev.txt')
class PhoneAudioTests(TestCase):
    def test_a_phone_recording_becomes_wav(self):
        from speech.audio import to_wav
        wav = to_wav(m4a(1.0))
        self.assertTrue(wav.startswith(b'RIFF'))
        self.assertAlmostEqual((len(wav) - 44) / 32000, 1.0, delta=0.1)  # 16 kHz, 16-bit, mono
        with self.assertRaises(Exception):
            to_wav(b'not audio at all')

    def test_the_app_can_send_m4a(self):
        client = Client(**APP)
        with patch('speech.services.transcribe', return_value=('नमस्ते', 'hi')) as transcribe:
            response = client.post('/api/v1/speech/transcribe/', {
                'audio': SimpleUploadedFile('speech.m4a', m4a(0.5), 'audio/mp4'), 'language': 'hi'})
        self.assertEqual(response.json(), {'text': 'नमस्ते', 'language': 'hi'})
        data, content_type = transcribe.call_args.args[:2]
        self.assertEqual((content_type, data[:4]), ('audio/wav', b'RIFF'))
        broken = client.post('/api/v1/speech/transcribe/', {'audio': SimpleUploadedFile('x.m4a', b'junk', 'audio/mp4')})
        self.assertEqual(broken.status_code, 400)


@override_settings(LLM_KEYS={'groq': 'k'})
class AppConversationTests(TestCase):
    def turn(self, client, text, conversation=''):
        extra = {'HTTP_X_BIMASAKHI_CONVERSATION': conversation} if conversation else {}
        with fake_llm(FakeRouter({'intent': 'GENERAL'}), FakeAgent('ok')):
            response = client.post('/api/v1/chat/messages/', json.dumps({'message': text}), content_type='application/json', **extra)
            lines = b''.join(response.streaming_content).decode().splitlines()
        return json.loads(lines[-1])

    def test_a_guest_keeps_the_conversation_without_cookies(self):
        first = self.turn(Client(**APP), 'first question')
        second = self.turn(Client(**APP), 'second question', first['conversation'])
        self.assertEqual(first['conversation'], second['conversation'])
        history = Client(**APP).get('/api/v1/chat/history/', HTTP_X_BIMASAKHI_CONVERSATION=first['conversation']).json()
        self.assertEqual([m['text'] for m in history['messages']], ['first question', 'ok', 'second question', 'ok'])
        self.assertEqual(Client(**APP).get('/api/v1/chat/history/', HTTP_X_BIMASAKHI_CONVERSATION='junk').json()['messages'], [])

    def test_a_signed_in_customers_conversation_is_theirs_alone(self):
        token = Token.objects.create(user=make_user()).key
        mine = self.turn(Client(HTTP_AUTHORIZATION=f'Token {token}', **APP), 'private')['conversation']
        other = Client(**APP).get('/api/v1/chat/history/', HTTP_X_BIMASAKHI_CONVERSATION=mine).json()
        self.assertEqual(other['messages'], [])


class DevPreviewTests(TestCase):
    def test_cors_only_for_the_preview_and_only_while_debugging(self):
        origin = {'HTTP_ORIGIN': 'http://localhost:8081'}
        with override_settings(DEBUG=True):
            self.assertEqual(Client().options('/api/v1/config/', **origin)['Access-Control-Allow-Origin'], 'http://localhost:8081')
            self.assertNotIn('Access-Control-Allow-Origin', Client().get('/api/v1/config/', HTTP_ORIGIN='https://evil.example'))
        self.assertNotIn('Access-Control-Allow-Origin', Client().get('/api/v1/config/', **origin))
