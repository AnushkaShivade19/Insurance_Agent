import base64
import json
from unittest.mock import Mock, patch

import requests
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from core import languages
from speech import services
from speech.providers import bhashini, sarvam


def reply(body):
    return Mock(status_code=200, json=lambda: body, raise_for_status=lambda: None)


class LanguageTests(SimpleTestCase):
    def test_normalize(self):
        for given, expected in (('hi-IN', 'hi'), ('HI', 'hi'), ('or-IN', 'od'), ('fr', 'en'), (None, 'en'), ('', 'en')):
            self.assertEqual(languages.normalize(given), expected)


    def test_detect_tells_hindi_from_marathi(self):
        for text, code in (
                ('पावसामुळे माझ्या पिकाचे नुकसान झाले', 'mr'), ('काल झाले, दीड लाख रुपयांचे नुकसान झाले', 'mr'),
                ('प्रीमियम म्हणजे काय?', 'mr'), ('बारिश से मेरी फसल बर्बाद हो गई', 'hi'), ('मुझे पॉलिसी चाहिए', 'hi'),
                ('चाळीस हजार', ''), ('40000', ''), ('mera claim', ''), ('ਮੀਂਹ ਨਾਲ ਫਸਲ ਖਰਾਬ ਹੋਈ।', 'pa'),
                ('বৃষ্টিতে ফসল নষ্ট হয়েছে।', 'bn'), ('பயிர் காப்பீடு', 'ta'), ('ବର୍ଷା', 'od'), ('Kisan plan ची माहिती हवी आहे', 'mr')):
            self.assertEqual(languages.detect(text), code, text)

    def test_language_names_from_a_model(self):
        for value, code in (('Marathi', 'mr'), ('mr-IN', 'mr'), ('TA', 'ta'), ('', ''), (None, ''), ('French', '')):
            self.assertEqual(languages.from_model(value), code)


@override_settings(SARVAM_API_KEY='k', SARVAM_STT_MODEL='saaras:v4', SARVAM_TTS_MODEL='bulbul:v3', SARVAM_TTS_SPEAKER='priya')
class SarvamTests(SimpleTestCase):
    def test_speech_to_text_request(self):
        with patch('speech.providers.sarvam.requests.post', return_value=reply({'transcript': 'नमस्ते', 'language_code': 'mr-IN'})) as post:
            self.assertEqual(sarvam.transcribe(b'x', 'audio/wav', 'a.wav', 'mr'), ('नमस्ते', 'mr'))
        self.assertEqual(post.call_args.args[0], 'https://api.sarvam.ai/speech-to-text')
        self.assertEqual(post.call_args.kwargs['headers'], {'api-subscription-key': 'k'})
        self.assertEqual(post.call_args.kwargs['data']['language_code'], 'mr-IN')
        self.assertIn('premium', json.loads(post.call_args.kwargs['data']['keyterms']))

    def test_text_to_speech_request(self):
        audio = base64.b64encode(b'mp3').decode()
        with patch('speech.providers.sarvam.requests.post', return_value=reply({'audios': [audio]})) as post:
            self.assertEqual(sarvam.synthesize('नमस्ते', 'hi'), (b'mp3', 'audio/mpeg'))
        body = post.call_args.kwargs['json']
        self.assertEqual((body['text'], body['language_code'], body['speaker']), ('नमस्ते', 'hi-IN', 'priya'))


@override_settings(BHASHINI_USER_ID='u', BHASHINI_API_KEY='k')
class BhashiniTests(SimpleTestCase):
    CONFIG = {
        'pipelineInferenceAPIEndPoint': {'callbackUrl': 'https://compute', 'inferenceApiKey': {'name': 'Authorization', 'value': 'v'}},
        'pipelineResponseConfig': [{'config': [{'serviceId': 's1'}]}],
    }

    def setUp(self):
        cache.clear()

    def test_config_is_cached_between_calls(self):
        translated = {'pipelineResponse': [{'output': [{'target': 'फसल बीमा'}]}]}
        with patch('speech.providers.bhashini.requests.post',
                   side_effect=[reply(self.CONFIG), reply(translated), reply(translated)]) as post:
            for _ in range(2):
                self.assertEqual(bhashini.translate('Crop insurance', 'en', 'hi'), 'फसल बीमा')
        self.assertEqual(post.call_count, 3)
        self.assertEqual(post.call_args.args[0], 'https://compute')
        self.assertEqual(post.call_args.kwargs['headers'], {'Authorization': 'v'})

    def heard(self, language, content_type='audio/wav'):
        answer = {'pipelineResponse': [{'output': [{'source': 'ठीक'}]}]}
        cache.clear()
        with patch('speech.providers.bhashini.requests.post', side_effect=[reply(self.CONFIG), reply(answer)]) as post:
            self.assertEqual(bhashini.transcribe(b'x', content_type, 'a', language), ('ठीक', language))
        body = post.call_args.kwargs['json']
        return body['inputData'], body['pipelineTasks'][0]['config']

    def test_speech_goes_under_audio_not_input(self):
        data, config = self.heard('od')
        self.assertEqual(data, {'audio': [{'audioContent': base64.b64encode(b'x').decode()}]})
        self.assertEqual(config['language'], {'sourceLanguage': 'or'})
        self.assertEqual((config['audioFormat'], config['samplingRate']), ('wav', 16000))
        self.assertEqual(self.heard('hi', 'audio/mpeg')[1]['audioFormat'], 'mp3')

    def test_numbers_become_digits_only_where_that_is_reliable(self):
        for language, expected in (('hi', True), ('gu', True), ('mr', False), ('pa', False), ('ta', False), ('bn', False)):
            self.assertEqual('itn' in self.heard(language)[1]['postProcessors'], expected, language)

    def test_unknown_audio_or_language_is_not_sent(self):
        for content_type, language in (('audio/webm', 'hi'), ('audio/wav', None)):
            with self.assertRaises(ValueError):
                bhashini.transcribe(b'x', content_type, 'a', language)

    def test_voice_is_compressed(self):
        for data, kind in ((b'ID3x', 'audio/mpeg'), (b'RIFFx', 'audio/wav')):
            answer = {'pipelineResponse': [{'audio': [{'audioContent': base64.b64encode(data).decode()}]}]}
            cache.clear()
            with patch('speech.providers.bhashini.requests.post', side_effect=[reply(self.CONFIG), reply(answer)]) as post:
                self.assertEqual(bhashini.synthesize('नमस्ते', 'hi'), (data, kind))
        self.assertIn('high-compression', post.call_args.kwargs['json']['pipelineTasks'][0]['config']['postProcessors'])

    def test_split_amounts_are_joined_again(self):
        def translate(text, answer):
            made = {'pipelineResponse': [{'output': [{'target': answer}]}]}
            cache.clear()
            with patch('speech.providers.bhashini.requests.post', side_effect=[reply(self.CONFIG), reply(made)]):
                return bhashini.translate(text, 'en', 'ta')
        self.assertEqual(translate('Loss is 40000', '40, 000 ரூபாய்'), '40,000 ரூபாய்')
        self.assertEqual(translate('Call 112, 100', '112, 100'), '112, 100')

    def test_expired_compute_key_is_fetched_again_once(self):
        answer = {'pipelineResponse': [{'output': [{'target': 'ok'}]}]}
        expired = Mock(status_code=401)
        with patch('speech.providers.bhashini.requests.post',
                   side_effect=[reply(self.CONFIG), expired, reply(self.CONFIG), reply(answer)]) as post:
            self.assertEqual(bhashini.translate('x', 'en', 'hi'), 'ok')
        self.assertEqual(post.call_count, 4)

    def test_dropped_connection_is_tried_again_but_a_slow_answer_is_not(self):
        for error, calls in ((requests.ConnectionError, 2), (requests.ReadTimeout, 1), (requests.ConnectTimeout, 1)):
            with patch('speech.providers.bhashini.requests.post', side_effect=error) as post, self.assertRaises(error):
                bhashini.translate('x', 'en', 'hi')
            self.assertEqual(post.call_count, calls, error)


class FallbackTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    def providers(self, **results):
        made = {}
        for name, result in results.items():
            mock = Mock()
            mock.available.return_value = True
            mock.synthesize.side_effect = [result] if not isinstance(result, Exception) else result
            mock.transcribe.side_effect = [result] if not isinstance(result, Exception) else result
            made[name] = mock
        return patch.object(services, 'PROVIDERS', made)

    @override_settings(SPEECH_TTS_PROVIDERS=['a', 'b'])
    def test_next_provider_is_used_and_audio_is_cached(self):
        with self.providers(a=RuntimeError('down'), b=(b'wav', 'audio/wav')):
            self.assertEqual(services.synthesize('hello', 'en').provider, 'b')
            self.assertEqual(services.synthesize('hello', 'en').provider, 'b')

    @override_settings(SPEECH_STT_PROVIDERS=['a', 'b'])
    def test_empty_transcript_tries_the_next(self):
        with self.providers(a=('  ', 'hi'), b=('नमस्ते', 'hi')):
            self.assertEqual(services.transcribe(b'x', 'audio/wav', 'a.wav', 'hi'), ('नमस्ते', 'hi'))

    @override_settings(SPEECH_STT_PROVIDERS=['a', 'b'])
    def test_silence_is_not_an_outage(self):
        with self.providers(a=RuntimeError('down'), b=('', 'hi')):
            self.assertEqual(services.transcribe(b'x', 'audio/wav', 'a.wav', 'hi'), ('', 'hi'))
        with self.providers(a=RuntimeError('down'), b=RuntimeError('down')), self.assertRaises(services.SpeechUnavailable):
            services.transcribe(b'x', 'audio/wav', 'a.wav', 'hi')

    @override_settings(SPEECH_TTS_PROVIDERS=['a'])
    def test_all_down(self):
        with self.providers(a=RuntimeError('down')), self.assertRaises(services.SpeechUnavailable):
            services.synthesize('hello', 'en')

    def test_speakable_text(self):
        self.assertEqual(services.speakable('**Hi** <b>there</b>\n- one\n- two'), 'Hi there one two')
        long = 'This is a sentence. ' * 200
        self.assertLessEqual(len(services.speakable(long)), services.MAX_SPOKEN_CHARS)
        self.assertTrue(services.speakable(long).endswith('.'))


class ViewTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_synthesize(self):
        url = reverse('speech_synthesize')
        with patch('speech.services.synthesize', return_value=services.Audio(b'mp3', 'audio/mpeg', 'sarvam')) as speak:
            response = self.client.post(url, '{"text": "hi", "language": "hi-IN"}', content_type='application/json')
        self.assertEqual(response.content, b'mp3')
        speak.assert_called_with('hi', 'hi')
        for body in ('{}', '[]', 'x', '{"text": " "}'):
            self.assertEqual(self.client.post(url, body, content_type='application/json').status_code, 400)
        with patch('speech.services.synthesize', side_effect=services.SpeechUnavailable):
            self.assertEqual(self.client.post(url, '{"text": "hi"}', content_type='application/json').status_code, 503)

    def test_transcribe(self):
        url = reverse('speech_transcribe')
        audio = SimpleUploadedFile('a.wav', b'RIFF', 'audio/wav')
        with patch('speech.services.transcribe', return_value=('नमस्ते', 'hi')):
            response = self.client.post(url, {'audio': audio, 'language': 'hi'})
        self.assertEqual(response.json(), {'text': 'नमस्ते', 'language': 'hi'})
        self.assertEqual(self.client.post(url).status_code, 400)
        self.assertEqual(self.client.post(url, {'audio': SimpleUploadedFile('a.exe', b'MZ', 'application/x-msdownload')}).status_code, 400)
