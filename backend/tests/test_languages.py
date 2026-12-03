"""The 23 languages: telling them apart, what each can do, and the Bhashini bridge for the ones the model writes poorly."""
import json
import tempfile
from pathlib import Path
from unittest.mock import Mock, patch

from django.core.management import call_command
from django.test import Client, SimpleTestCase, TestCase, override_settings

from chatbot.models import Message
from chatbot.services import translate_answer
from core import languages, locales
from core.languages import language_of, normalize, script_of
from speech import services as speech
from speech.providers import bhashini, edge, groq, sarvam
from tests.helpers import FakeAgent, FakeRouter, fake_llm

APP = {'HTTP_X_BIMASAKHI_CLIENT': 'expo/1'}


def tag(texts, source, target):
    return [f'<{target}:{text}>' for text in texts]


class ScriptTests(SimpleTestCase):
    def test_all_the_languages_bhashini_translates(self):
        self.assertEqual(len(languages.LANGUAGES), 23)
        self.assertTrue(set(languages.LANGUAGES) - {'od'} <= bhashini.TRANSLATES | {'en'})

    def test_every_script_points_to_a_language(self):
        for text, code in (('اردو میں بات کریں', 'ur'), ('ᱥᱟᱱᱛᱟᱲᱤ ᱯᱟᱹᱨᱥᱤ', 'sat'), ('ꯃꯤꯇꯩꯂꯣꯟ', 'mni'),
                           ('বাংলা ভাষা', 'bn'), ('ગુજરાતી', 'gu'), ('Hello', '')):
            self.assertEqual(language_of(text, 'en'), code, text)

    def test_a_chosen_language_wins_when_its_script_fits(self):
        self.assertEqual(language_of('मलाई बीमा चाहियो', 'ne'), 'ne')
        self.assertEqual(language_of('سلام، مدد چاہیے', 'sd'), 'sd')
        self.assertEqual(language_of('অসমীয়া', 'as'), 'as')
        # Hindi and Marathi still decide by their words.
        self.assertEqual(language_of('मुझे पॉलिसी चाहिए', 'mr'), 'hi')
        # A script that does not fit the choice: the script decides.
        self.assertEqual(language_of('বাংলা ভাষা', 'ks'), 'bn')

    def test_scripts_and_old_codes(self):
        self.assertEqual(script_of('abc ᱥᱟᱱᱛᱟᱲᱤ'), 'Olck')
        self.assertEqual(normalize('or-IN'), 'od')
        self.assertEqual(normalize('kok'), 'gom')
        self.assertEqual(languages.from_model('Santali'), 'sat')


@override_settings(SPEECH_STT_PROVIDERS=['bhashini', 'sarvam'], SPEECH_TTS_PROVIDERS=['bhashini', 'sarvam', 'edge'])
class SpeechSupportTests(SimpleTestCase):
    def only_bhashini(self):
        return (patch.object(bhashini, 'available', return_value=True), patch.object(sarvam, 'available', return_value=False),
                patch.object(edge, 'available', return_value=False))

    def test_what_each_language_can_do(self):
        a, b, c = self.only_bhashini()
        with a, b, c:
            self.assertTrue(speech.can_transcribe('ur'))
            self.assertFalse(speech.can_speak('ur'))
            self.assertTrue(speech.can_speak('mni'))
            self.assertFalse(speech.can_transcribe('mni'))
            self.assertFalse(speech.can_transcribe('sat') or speech.can_speak('sat'))

    @override_settings(SARVAM_STT_MODEL='saarika:v2.5')  # older Sarvam models hear only 11 languages
    def test_a_provider_is_not_asked_for_a_language_it_lacks(self):
        with patch.object(sarvam, 'available', return_value=True), patch.object(bhashini, 'available', return_value=False), \
                patch.object(sarvam, 'transcribe') as transcribe, self.assertRaises(speech.SpeechUnavailable):
            speech.transcribe(b'x', 'audio/wav', 'a.wav', 'ur')
        transcribe.assert_not_called()


class BridgeTests(TestCase):
    def test_an_answer_keeps_its_lists(self):
        with patch('speech.services.translate_many', side_effect=tag):
            out = translate_answer('Here is help. Call us today.\n- **One** thing\n\n2. Two', 'sat')
        self.assertEqual(out, '<sat:Here is help.> <sat:Call us today.>\n- <sat:One thing>\n\n2. <sat:Two>')

    def test_a_santali_question_is_answered_in_santali(self):
        router = FakeRouter({'intent': 'GENERAL'})
        with fake_llm(router, FakeAgent('You can claim on the app.')), \
                patch('speech.services.translate', return_value='I want to make a claim') as inward, \
                patch('speech.services.translate_many', side_effect=tag):
            response = Client(**APP).post('/api/v1/chat/messages/', {'message': 'ᱫᱟᱵᱤ ᱢᱮ', 'language': 'sat'}, content_type='application/json')
            final = json.loads(b''.join(response.streaming_content).decode().strip().splitlines()[-1])
        inward.assert_called_once_with('ᱫᱟᱵᱤ ᱢᱮ', 'sat', 'en')
        self.assertIn('I want to make a claim', str(router.seen[0]))  # the model worked in English
        self.assertEqual(final['text'], '<sat:You can claim on the app.>')
        self.assertEqual(final['language'], 'sat')
        question, answer = Message.objects.order_by('id')
        self.assertEqual((question.content, question.metadata['english']), ('ᱫᱟᱵᱤ ᱢᱮ', 'I want to make a claim'))
        self.assertEqual(answer.metadata['english'], 'You can claim on the app.')

    def test_hindi_is_not_bridged(self):
        with fake_llm(FakeRouter({'intent': 'GENERAL'}), FakeAgent('नमस्ते')), patch('speech.services.translate') as inward:
            response = Client(**APP).post('/api/v1/chat/messages/', {'message': 'मुझे मदद चाहिए', 'language': 'hi'}, content_type='application/json')
            b''.join(response.streaming_content)
        inward.assert_not_called()


class InterfaceTextTests(TestCase):
    def test_messages_for_a_language_and_the_config(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(locales, 'LOCALES_DIR', Path(folder)):
            Path(folder, 'sat.json').write_text(json.dumps({'ui': {'home': 'ᱚᱲᱟᱜ'}}), encoding='utf-8')
            locales.load.cache_clear()
            self.assertEqual(self.client.get('/api/messages/sat/').json(), {'home': 'ᱚᱲᱟᱜ'})
        locales.load.cache_clear()
        self.assertEqual(self.client.get('/api/messages/xx/').status_code, 404)
        first = self.client.get('/api/config/').json()['languages'][0]
        self.assertTrue({'hears', 'speaks', 'rtl'} <= set(first))

    def test_the_command_translates_only_what_changed(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(locales, 'LOCALES_DIR', Path(folder)), \
                patch('speech.services.translate_many', side_effect=tag) as translate:
            call_command('translate_interface', language=['sat'], stdout=open(Path(folder, 'log'), 'w'))
            made = json.loads(Path(folder, 'sat.json').read_text(encoding='utf-8'))
            self.assertEqual(made['ui']['home'], '<sat:Home>')
            self.assertEqual(len(made['chat']['SUGGESTIONS']), 4)
            self.assertTrue(made['chat']['FOLLOW_UPS']['INFO'][0].startswith('<sat:'))
            call_command('translate_interface', language=['sat'], stdout=open(Path(folder, 'log'), 'w'))
            self.assertEqual(translate.call_count, 1)
        locales.load.cache_clear()


@override_settings(SARVAM_API_KEY='key', SARVAM_STT_MODEL='saaras:v4', SPEECH_STT_PROVIDERS=['bhashini', 'sarvam'])
class SaarasTests(SimpleTestCase):
    def test_saaras_hears_all_23(self):
        with patch.object(bhashini, 'available', return_value=False):
            self.assertTrue(all(speech.can_transcribe(code) for code in languages.LANGUAGES))

    def test_konkani_is_sent_with_sarvams_code(self):
        reply = Mock(status_code=200, json=lambda: {'transcript': 'नमस्कार', 'language_code': 'kok-IN'})
        with patch.object(bhashini, 'available', return_value=False), patch('speech.providers.sarvam.requests.post', return_value=reply) as post:
            self.assertEqual(speech.transcribe(b'x', 'audio/wav', 'a.wav', 'gom'), ('नमस्कार', 'gom'))
        self.assertEqual(post.call_args.kwargs['data']['language_code'], 'kok-IN')
        self.assertEqual(post.call_args.kwargs['data']['model'], 'saaras:v4')


class ListenTests(SimpleTestCase):
    def test_a_full_stop_in_another_script_does_not_change_the_language(self):
        self.assertEqual(script_of('My crop was damaged. The loss is Rs 40,000।'), 'Latn')
        self.assertEqual(script_of('BS-DEMO-CROP की पॉलिसी कब खत्म होगी'), 'Deva')

    def test_close_languages_keep_what_the_customer_was_speaking(self):
        self.assertEqual(speech.choose_language('hi', 'pa'), 'pa')
        self.assertEqual(speech.choose_language('ne', 'od'), 'od')
        self.assertEqual(speech.choose_language('hi', 'en'), 'hi')   # switching from English is believed
        self.assertEqual(speech.choose_language('ta', 'pa'), 'ta')   # so is a language far apart
        self.assertEqual(speech.choose_language('', 'mr'), 'mr')

    @override_settings(SPEECH_STT_PROVIDERS=['bhashini'])
    def test_whisper_names_the_language_and_bhashini_writes_the_words(self):
        with patch.object(groq, 'available', return_value=True), patch.object(groq, 'detect', return_value=('ta', 'rough')), \
                patch.object(bhashini, 'available', return_value=True), \
                patch.object(bhashini, 'transcribe', return_value=('வணக்கம்', 'ta')) as written:
            self.assertEqual(speech.listen(b'x', 'audio/wav', 'a.wav', 'hi'), ('வணக்கம்', 'ta'))
        self.assertEqual(written.call_args.args[3], 'ta')

    @override_settings(SPEECH_STT_PROVIDERS=['bhashini'])
    def test_whispers_words_are_kept_when_nothing_else_can_hear(self):
        with patch.object(groq, 'available', return_value=True), patch.object(groq, 'detect', return_value=('sd', 'سنڌي لفظ')), \
                patch.object(bhashini, 'available', return_value=True):
            self.assertEqual(speech.listen(b'x', 'audio/wav', 'a.wav'), ('سنڌي لفظ', 'sd'))
