import hashlib
import json
from unittest.mock import Mock, patch

from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from chatbot.agent import fallback
from chatbot.agent.tools import ToolContext, build_tools
from insurance.models import PolicyDocument
from knowledge import ingest, policies, retriever
from knowledge.models import KnowledgeChunk
from tests.helpers import FakeAgent, FakeRouter, call, fake_llm


def entry(slug='acme-cattle', **extra):
    return {'slug': slug, 'title': 'Cattle Insurance', 'insurer': 'Acme', 'product_type': 'LIVESTOCK', 'kind': 'wordings', 'uin': 'U1',
            'pages': 2, 'source_url': f'https://acme.example/{slug}.pdf', 'download_url': 'https://mirror.example/x.pdf',
            'sha256': hashlib.sha256(b'%PDF-1').hexdigest(), **extra}


PAGES = ['The company pays when the insured cattle dies because of an accident or a disease during the period of cover.',
         'We do not pay for theft of the animal, or when the claim is received without the ear tag of the insured animal.']


def store(pages=PAGES, **extra):
    with patch('knowledge.policies.read_pages', return_value=pages):
        return policies.save(entry(**extra), b'%PDF-1')


class TextTests(SimpleTestCase):
    def test_headers_footers_and_split_words_are_repaired(self):
        words = ['alpha', 'beta', 'gamma', 'delta']
        words = ['alpha', 'beta', 'gamma', 'delta']
        pages = [f'Acme Insurance Ltd\nPage {n} of 4\nText {w} about hospi-\ntal {w}\nand more {w}.' for n, w in enumerate(words, 1)]
        self.assertEqual(policies.clean_pages(pages)[0], 'Text alpha about hospital alpha and more alpha.')
        self.assertEqual(policies.clean_pages(['a\x00b'])[0], 'ab')

    def test_chunks_know_their_page(self):
        pages = [f'{word} clause explains what the insurer pays when an insured event happens to the customer. ' * 8
                 for word in ('First', 'Second', 'Third')]
        found = policies.chunk_pages(pages)
        for number, word in enumerate(('First', 'Second', 'Third'), 1):
            self.assertTrue(any(page == number and word in text for page, text in found), word)
        self.assertEqual(sorted(page for page, _ in found), [page for page, _ in found])
        self.assertEqual(policies.chunk_pages(['1 2 3\n4 5 6']), [])

    def test_the_manifest_is_complete(self):
        entries = policies.manifest()
        self.assertEqual(len({e['slug'] for e in entries}), len(entries))
        for e in entries:
            self.assertTrue(e['source_url'].startswith('https://') and e['download_url'].startswith('https://'), e['slug'])
            self.assertEqual(len(e['sha256']), 64)
            self.assertLessEqual(len(e['slug']), 100)
            self.assertIn(e['product_type'], ('', 'HEALTH', 'LIFE', 'VEHICLE', 'CROP', 'PROPERTY', 'LIVESTOCK'))


class FetchTests(SimpleTestCase):
    def get(self, body):
        with patch('knowledge.policies.FOLDER') as folder, patch('knowledge.policies.requests.get') as get:
            folder.__truediv__.return_value.exists.return_value = False
            get.return_value = Mock(iter_content=lambda size: [body], raise_for_status=lambda: None)
            return policies.fetch(entry())

    def test_only_the_checked_file_is_accepted(self):
        self.assertEqual(self.get(b'%PDF-1'), b'%PDF-1')
        for bad in (b'%PDF-2', b'<html>'):
            with self.assertRaises(policies.PolicyFileError):
                self.get(bad)
        with patch('knowledge.policies.MAX_PDF_BYTES', 3), self.assertRaises(policies.PolicyFileError):
            self.get(b'%PDF-1')


class PolicySearchTests(TestCase):
    def setUp(self):
        retriever._corpus = None
        self.addCleanup(setattr, retriever, '_corpus', None)
        patcher = patch('knowledge.embeddings.available', return_value=False)
        patcher.start()
        self.addCleanup(patcher.stop)
        store()
        store(['Your home is covered against flood, fire and storm while it is a permanent building of brick or stone.'],
              slug='best-home', title='Home Insurance', insurer='Best', product_type='PROPERTY')

    def ask(self, intent='INFO', **args):
        ctx = ToolContext()
        return {t.name: t for t in build_tools(ctx, intent)}['search_policies'].invoke(args), ctx

    def test_answer_names_the_document_and_the_page(self):
        result, ctx = self.ask(query='cow dies of illness')
        self.assertIn('Acme', result)
        card = ctx.cards[0]
        self.assertEqual((card['type'], card['data'][0]['page']), ('policy_documents', 1))
        self.assertEqual(card['data'][0]['url'], 'https://acme.example/acme-cattle.pdf#page=1')

    def test_filters(self):
        self.assertNotIn('Best', self.ask(query='covered against', product_type='LIVESTOCK')[0])
        self.assertIn('Publishers: Acme, Best', self.ask(query='life cover', insurer='Kotak')[0])
        self.assertNotIn('Acme', self.ask(query='insured animal flood home', insurer='best')[0])
        self.assertIn('NO_RELEVANT', self.ask(query='spaceship warranty extension')[0])

    def test_claim_and_recommend_turns_can_search_documents(self):
        for intent in ('CLAIM', 'RECOMMEND', 'POLICY', 'INFO'):
            self.assertIn('search_policies', [t.name for t in build_tools(ToolContext(), intent)], intent)

    def test_site_search_leaves_the_documents_out(self):
        ctx = ToolContext()
        result = {t.name: t for t in build_tools(ctx, 'INFO')}['search_knowledge'].invoke({'query': 'cattle dies disease'})
        self.assertIn('NO_RELEVANT', result)

    def test_at_most_so_many_chunks_from_one_document(self):
        store(['The insured cattle is covered for disease and accident in the period of this cover as the schedule says. ' * 60],
              slug='long', insurer='Long')
        hits = retriever.search('cattle disease', source_types=('policy',), limit=5, per_source=2)
        self.assertEqual(max([h.chunk.source_id for h in hits].count(s) for s in ('long', 'acme-cattle')), 2)

    def test_a_synonym_helps_but_the_exact_word_wins(self):
        store(['The insured buffalo is covered for every disease that the veterinary surgeon can name in a certificate.'],
              slug='buffalo', insurer='Buffalo')
        self.assertEqual(retriever.search('buffalo disease', source_types=('policy',))[0].chunk.source_id, 'buffalo')

    def test_rebuilding_site_knowledge_keeps_documents_and_reload_replaces_them(self):
        before = KnowledgeChunk.objects.filter(source_type='policy').count()
        ingest.sync_all()
        self.assertEqual(KnowledgeChunk.objects.filter(source_type='policy').count(), before)
        store()
        self.assertEqual(KnowledgeChunk.objects.filter(source_type='policy').count(), before)
        self.assertEqual(policies.remove_missing(['best-home']), 1)
        self.assertFalse(KnowledgeChunk.objects.filter(source_id='acme-cattle').exists())

    def test_information_must_come_from_a_search(self):
        agent = FakeAgent(call('search_policies', query='cattle disease'), 'Acme pays for disease.')
        with override_settings(LLM_KEYS={'groq': 'k'}), fake_llm(FakeRouter({'intent': 'INFO'}), agent):
            events = [json.loads(line) for line in b''.join(self.client.post(
                reverse('chat_message'), {'message': 'which policy pays for disease?', 'language': 'en'},
                content_type='application/json').streaming_content).splitlines()]
        self.assertEqual(agent.forced, [True, False])
        self.assertEqual([c['data'][0]['insurer'] for c in events[-1]['cards']], ['Acme'])

    def test_without_a_model_only_links_are_shown(self):
        ctx = ToolContext()
        text, _ = fallback.answer('cattle disease cover', ctx)
        self.assertNotIn('The company pays', text)
        self.assertEqual([c['type'] for c in ctx.cards], ['policy_documents'])
        self.assertEqual(ctx.sources, [])

    def test_public_list(self):
        listed = self.client.get(reverse('policy_documents')).json()
        self.assertEqual({d['slug'] for d in listed}, set(PolicyDocument.objects.values_list('slug', flat=True)))
        self.assertNotIn('sha256', listed[0])

    def test_only_documents_the_answer_names_are_shown(self):
        from chatbot.services import used_documents
        rows = [{'insurer': 'Acme', 'title': 'Cattle Insurance'}, {'insurer': 'Government of India', 'title': 'PMFBY guidelines 2023'}]
        self.assertEqual([r['insurer'] for r in used_documents(rows, 'ACME pays for this.', 'en')], ['Acme'])
        self.assertEqual([r['insurer'] for r in used_documents(rows, 'Under PMFBY, tell them in 72 hours.', 'en')], ['Government of India'])
        self.assertEqual(used_documents(rows, 'I did not find it.', 'en'), [])
        self.assertEqual(used_documents(rows, 'माहिती सापडली नाही', 'mr'), rows)


class VectorTests(TestCase):
    def test_batches_are_checked(self):
        from knowledge import embeddings
        with override_settings(LLM_KEYS={'gemini': 'k'}, EMBEDDING_DIMENSIONS=2):
            for rows, fine in (([[3.0, 4.0], [0.0, 2.0]], True), ([[3.0, 4.0]], False), ([[1.0], [1.0]], False)):
                with patch('litellm.embedding', return_value=Mock(data=[{'embedding': r} for r in rows])) as call_:
                    if fine:
                        self.assertEqual(embeddings.embed_documents([('a', 'x'), ('b', 'y')]), [[0.6, 0.8], [0.0, 1.0]])
                        self.assertEqual(call_.call_args.kwargs['model'], 'gemini/gemini-embedding-2')
                    else:
                        with self.assertRaises(ValueError):
                            embeddings.embed_documents([('a', 'x'), ('b', 'y')])

    def test_embedding_goes_on_where_it_stopped(self):
        store()
        with patch('knowledge.ingest.EMBED_BATCH', 1), patch.multiple('knowledge.embeddings', available=lambda: True, model_id=lambda: 'm'):
            with patch('knowledge.embeddings.embed_documents', side_effect=[[[1.0]], RuntimeError('quota')]):
                self.assertEqual(ingest.embed_missing(), (1, KnowledgeChunk.objects.count() - 1))
            with patch('knowledge.embeddings.embed_documents', side_effect=lambda pairs: [[1.0]] * len(pairs)):
                self.assertEqual(ingest.embed_missing()[1], 0)

    def test_sql_is_parameterised(self):
        from knowledge import vectors
        sql, values = vectors.nearest_sql([0.5], "m'; DROP", product_type='CROP', source_types=('policy',), sources={"x'": 1})
        self.assertEqual(sql.count('%s'), len(values))
        self.assertNotIn('DROP', sql)
        self.assertEqual(vectors.literal([0.5, -1]), '[0.500000,-1.000000]')


class NamedDocumentTests(TestCase):
    def test_a_document_named_in_the_question_is_searched_alone(self):
        from chatbot.agent.search import named_documents
        for slug, title in (('a', 'PMSBY (Suraksha Bima) accident insurance rules'), ('b', 'Cattle Insurance policy wording'),
                            ('c', 'Cattle Insurance brochure'), ('d', 'my:Optima Secure'), ('e', 'Optima Restore')):
            PolicyDocument.objects.create(slug=slug, title=title, insurer='X', kind='wordings', source_url='https://x.example', sha256='x')
        every = list(PolicyDocument.objects.all())
        def names(query):
            return sorted(d.slug for d in named_documents(query, every))
        self.assertEqual(names('PMSBY annual premium'), ['a'])
        self.assertEqual(names('optima secure room rent'), ['d'])
        self.assertEqual(names('cow died of disease cattle insurance'), ['a', 'b', 'c', 'd', 'e'])


class PacingTests(SimpleTestCase):
    def test_only_a_per_minute_limit_is_waited_out(self):
        class RateLimitError(Exception):
            pass
        self.assertEqual(ingest._wait_for(RateLimitError('429 ... Please retry in 3.5s.')), 4.5)
        self.assertEqual(ingest._wait_for(RateLimitError('429 quota')), 60)
        self.assertIsNone(ingest._wait_for(RateLimitError('429 requests per day exceeded')))
        self.assertIsNone(ingest._wait_for(ValueError('bad size')))
        self.assertEqual(ingest._wait_for(RateLimitError('retry in 500s')), 90)


class VectorPauseTests(TestCase):
    def test_a_refusal_pauses_vector_search(self):
        from django.core.cache import cache
        cache.clear()
        store()
        KnowledgeChunk.objects.update(embedding=[1.0], embedding_model='m')
        failing = Mock(side_effect=RuntimeError('429 per day'))
        with patch.multiple('knowledge.embeddings', available=lambda: True, model_id=lambda: 'm', embed_query=failing):
            retriever.search('cattle disease')
            retriever.search('cattle theft')
        self.assertEqual(failing.call_count, 1)
        self.assertTrue(retriever.search('cattle disease', source_types=('policy',)))  # keywords still answer
        cache.clear()
