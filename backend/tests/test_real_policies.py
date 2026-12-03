"""Real policies made from the library: grouping papers, summaries per language, and audio."""
import json
import tempfile
from pathlib import Path
from unittest.mock import patch

from django.test import TestCase

from insurance import catalog
from insurance.models import PolicyDocument
from speech.services import Audio


def paper(slug, title, insurer='LIC', kind='wordings', product_type='LIFE'):
    return PolicyDocument.objects.create(slug=slug, title=title, insurer=insurer, product_type=product_type, kind=kind,
                                         uin='', source_url=f'https://example.com/{slug}.pdf', pages=3, sha256=slug)


class CatalogTests(TestCase):
    def setUp(self):
        catalog.clear()
        self.addCleanup(catalog.clear)
        paper('a', 'One Year Renewable Group Micro Term Assurance')
        paper('b', 'Group Micro Term Assurance salient features', kind='brochure')
        paper('c', 'Two Wheeler Insurance policy wording', insurer='Go Digit', product_type='VEHICLE')
        paper('d', 'Two Wheeler Liability Only customer information sheet', insurer='Go Digit', kind='cis', product_type='VEHICLE')
        paper('e', 'Grievance Redressal System Handbook', insurer='IRDAI', kind='guidelines', product_type='')

    def test_papers_of_one_policy_go_together_and_rulebooks_are_left_out(self):
        found = {p['name']: [d['kind'] for d in p['documents']] for p in catalog.policies()}
        self.assertEqual(found, {
            'Group Micro Term Assurance': ['brochure', 'wordings'],  # the brochure first, for a reader
            'Two Wheeler Insurance': ['wordings'],
            'Two Wheeler Liability Only': ['cis'],
        })

    def test_summary_in_the_language_asked_for_or_english(self):
        policy_id = catalog.policies()[0]['id']
        english = {'summary': 'Life cover.', 'covers': ['Death'], 'not_covered': [], 'who': '', 'source': 'x1'}
        with tempfile.TemporaryDirectory() as folder, patch.object(catalog, 'SUMMARY_DIR', Path(folder)):
            Path(folder, 'en.json').write_text(json.dumps({policy_id: english}), encoding='utf-8')
            Path(folder, 'hi.json').write_text(json.dumps({policy_id: {**english, 'summary': 'जीवन बीमा।'}}), encoding='utf-8')
            Path(folder, 'mr.json').write_text(json.dumps({policy_id: {**english, 'summary': 'जुने', 'source': 'old'}}), encoding='utf-8')
            catalog.clear()
            self.assertEqual(catalog.summary(policy_id, 'hi')['summary'], 'जीवन बीमा।')
            self.assertEqual(catalog.summary(policy_id, 'mr'), {**{k: english[k] for k in ('summary', 'covers', 'not_covered', 'who')}, 'language': 'en'})

            rows = self.client.get('/api/real-policies/?lang=hi').json()
            self.assertEqual(len(rows), 3)
            detail = self.client.get(f'/api/real-policies/{policy_id}/?lang=hi').json()
            self.assertEqual((detail['text']['summary'], detail['documents'][0]['kind']), ('जीवन बीमा।', 'brochure'))
            with patch('speech.services.synthesize', return_value=Audio(b'mp3', 'audio/mpeg', 'bhashini')) as voice:
                audio = self.client.get(f'/api/real-policies/{policy_id}/audio/?lang=hi')
            self.assertEqual((audio.status_code, audio.content), (200, b'mp3'))
            self.assertIn('जीवन बीमा।', voice.call_args.args[0])
            self.assertEqual(voice.call_args.args[1], 'hi')
        self.assertEqual(self.client.get('/api/real-policies/nothing/').status_code, 404)

    def test_names_in_the_language_script_with_english_kept_for_search(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(catalog, 'NAMES_DIR', Path(folder)):
            Path(folder, 'mr.json').write_text(json.dumps({'Go Digit': 'गो डिजिट', 'Two Wheeler Insurance': 'टू व्हीलर इन्शुरन्स'},
                                                          ensure_ascii=False), encoding='utf-8')
            catalog.clear()
            rows = {r['name_en']: r for r in self.client.get('/api/real-policies/?lang=mr').json()}
            bike = rows['Two Wheeler Insurance']
            self.assertEqual((bike['name'], bike['insurer'], bike['insurer_en']), ('टू व्हीलर इन्शुरन्स', 'गो डिजिट', 'Go Digit'))
            self.assertEqual(rows['Group Micro Term Assurance']['name'], 'Group Micro Term Assurance')  # none yet: English
            self.assertEqual(catalog.local('Go Digit', 'en'), 'Go Digit')
            self.assertEqual(catalog.local('Go Digit', 'ta'), 'Go Digit')  # no file for Tamil
