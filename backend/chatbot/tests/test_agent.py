import json
from datetime import timedelta
from unittest.mock import patch

from django.core.cache import cache
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import Agent
from chatbot.agent.graph import unsupported_amounts
from chatbot.agent.tools import ToolContext, build_tools
from chatbot.models import Conversation, Message
from claims.models import Claim
from insurance.models import FAQ
from insurance.recommend import recommend
from knowledge import ingest, retriever
from knowledge.models import KnowledgeChunk
from tests.helpers import FakeAgent, FakeRouter, call, fake_llm, make_policy, make_product, make_user, photo


class ChatCase(TestCase):
    def setUp(self):
        cache.clear()

    def send(self, text, language='en'):
        response = self.client.post(reverse('chat_message'), json.dumps({'message': text, 'language': language}),
                                    content_type='application/json')
        self.assertEqual(response.status_code, 200)
        events = [json.loads(line) for line in b''.join(response.streaming_content).decode().splitlines()]
        return events[-1]

    def cards(self, event):
        return {c['type']: c['data'] for c in event['cards']}


@override_settings(LLM_KEYS={'groq': 'test-key'})
class AgentFlowTests(ChatCase):
    def setUp(self):
        super().setUp()
        self.product = make_product('CROP', name='Kisan Plan')
        ingest.sync_all()
        patcher = patch('knowledge.embeddings.available', return_value=False)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_out_of_scope_is_refused_in_the_users_language_without_the_large_model(self):
        agent = FakeAgent()
        with fake_llm(FakeRouter({'intent': 'OUT_OF_SCOPE', 'language': 'hi'}), agent):
            event = self.send('क्रिकेट स्कोर?')
        self.assertIn('बीमा', event['text'])
        self.assertEqual(event['language'], 'hi')
        self.assertEqual(agent.seen, [])

    def test_agent_searches_then_answers_with_sources(self):
        agent = FakeAgent(call('search_knowledge', query='crop plan premium'), 'The Kisan Plan costs ₹1,200 a year.')
        with fake_llm(FakeRouter({'intent': 'INFO'}), agent):
            event = self.send('How much is the crop plan?')
        self.assertEqual(event['text'], 'The Kisan Plan costs ₹1,200 a year.')
        self.assertIn('Kisan Plan', [s['title'] for s in event['sources']])

    def test_everything_found_is_in_the_first_prompt(self):
        agent = FakeAgent('The Kisan Plan costs ₹1,200 a year.')
        router = FakeRouter({'intent': 'INFO', 'questions': ['crop plan premium', 'claim process for crop', '  ', 'a', 'b']})
        with fake_llm(router, agent):
            event = self.send('How much is the crop plan and how do I claim?')
        prompt = agent.seen[0][0].content
        for text in ('FOUND BY SEARCHING', 'Question: crop plan premium', 'Question: claim process for crop', 'Kisan Plan'):
            self.assertIn(text, prompt)
        self.assertNotIn('Question: b', prompt)  # three parts at most
        self.assertEqual((len(agent.seen), agent.forced), (1, [False]))
        self.assertEqual(event['text'], 'The Kisan Plan costs ₹1,200 a year.')  # the amount was in what was found
        self.assertTrue(event['suggestions'])

    def test_a_question_that_finds_nothing_must_be_searched_again(self):
        agent = FakeAgent(call('search_policies', query='crop'), 'In general, a nominee receives the money.')
        with fake_llm(FakeRouter({'intent': 'INFO', 'search_query': 'zzzz qqqq'}), agent):
            self.send('zzzz?')
        self.assertEqual(agent.forced, [True, False])
        self.assertNotIn('FOUND BY SEARCHING (', agent.seen[0][0].content)

    def test_questions_about_other_things_are_answered(self):
        agent = FakeAgent('Sow wheat in November.')
        with fake_llm(FakeRouter({'intent': 'GENERAL'}), agent):
            event = self.send('When should I sow wheat?')
        self.assertEqual((event['text'], event['intent'], agent.forced), ('Sow wheat in November.', 'GENERAL', [False]))

    def test_agent_may_search_again_when_nothing_is_found(self):
        agent = FakeAgent(call('search_knowledge', query='zzzz qqqq'), call('search_knowledge', query='crop plan'), 'Found it.')
        with fake_llm(FakeRouter({'intent': 'INFO'}), agent):
            event = self.send('?')
        self.assertIn('NO_RELEVANT_RESULTS', agent.seen[1][-1].content)
        self.assertEqual(event['text'], 'Found it.')

    def test_invented_amount_is_sent_back_once(self):
        agent = FakeAgent(call('search_knowledge', query='crop plan'), 'It costs ₹999.', 'It costs ₹1,200.')
        with fake_llm(FakeRouter({'intent': 'INFO'}), agent):
            event = self.send('Price?')
        self.assertEqual(event['text'], 'It costs ₹1,200.')
        self.assertIn('999', agent.seen[2][-1].content)
        self.assertEqual(agent.tools[-1], [])  # the rewrite gets no tools

    def test_step_limit_stops_a_tool_loop(self):
        agent = FakeAgent(*[call('search_knowledge', query='crop')] * 5, 'Enough.')
        with fake_llm(FakeRouter({'intent': 'INFO'}), agent):
            event = self.send('loop')
        self.assertEqual(event['text'], 'Enough.')
        self.assertEqual(agent.tools[-1], [])

    def test_empty_replies_end_in_the_fallback_not_a_loop(self):
        with fake_llm(FakeRouter({'intent': 'INFO'}), FakeAgent(*[''] * 20)):
            event = self.send('crop plan')
        self.assertIn('Kisan Plan', event['text'])

    def test_model_failure_falls_back_to_keywords_and_claim_guide(self):
        with fake_llm(FakeRouter(RuntimeError('403')), FakeAgent()):
            event = self.send('my crop has damage, I want to claim')
        self.assertEqual(event['intent'], 'CLAIM')
        self.assertEqual(self.cards(event)['claim_process']['product_type'], 'CROP')

    def test_failing_tool_does_not_break_the_turn(self):
        agent = FakeAgent(call('search_knowledge'), 'Sorry, please try again.')  # missing argument
        with fake_llm(FakeRouter({'intent': 'INFO'}), agent):
            event = self.send('hello')
        self.assertIn('failed', agent.seen[1][-1].content)
        self.assertEqual(event['text'], 'Sorry, please try again.')

    def test_history_and_short_answers_reach_the_router(self):
        router = FakeRouter({'intent': 'RECOMMEND'}, {'intent': 'RECOMMEND'})
        with fake_llm(router, FakeAgent('What is your occupation?', 'Thanks.')):
            self.send('Find a policy')
            self.send('farmer')
        text = [m.content for m in router.seen[1]]
        self.assertIn('What is your occupation?', text)
        self.assertEqual(text[-1], 'farmer')

    def test_recommendation_card(self):
        agent = FakeAgent(call('recommend_policies', age=35, occupation='farmer'), 'The Kisan Plan suits you.')
        with fake_llm(FakeRouter({'intent': 'RECOMMEND'}), agent):
            event = self.send('35, farmer')
        self.assertEqual(self.cards(event)['policies'][0]['name'], 'Kisan Plan')

    def test_language_is_detected_per_message(self):
        with fake_llm(FakeRouter({'intent': 'GREETING', 'language': 'te'}), FakeAgent()):
            event = self.send('నమస్తే')
        self.assertEqual(event['language'], 'te')


@override_settings(LLM_KEYS={'groq': 'test-key'})
class ClaimConversationTests(ChatCase):
    def setUp(self):
        super().setUp()
        self.user = make_user()
        self.policy = make_policy(self.user, make_product('LIVESTOCK', name='Pashu Plan'))

    def test_guest_gets_the_process_and_a_login_button(self):
        agent = FakeAgent(call('get_claim_process', product_type='LIVESTOCK'), 'Please log in to continue.')
        with fake_llm(FakeRouter({'intent': 'CLAIM'}), agent):
            event = self.send('my buffalo died')
        cards = self.cards(event)
        self.assertIn('login', cards)
        self.assertTrue(cards['claim_process']['steps'])
        self.assertEqual(agent.tools[0], ['get_claim_process', 'search_knowledge', 'search_policies'])

    def test_whole_claim_from_first_message_to_submission(self):
        self.client.force_login(self.user)
        day = (timezone.localdate() - timedelta(days=2)).isoformat()
        router = FakeRouter(*[{'intent': 'CLAIM'}] * 2)
        agent = FakeAgent(
            call('save_claim_details', policy_number='BS-1', description='My buffalo died of fever'), 'When did it happen?',
            call('save_claim_details', policy_number='BS-1', incident_date=day, amount=40000), 'Please upload the documents.')
        with fake_llm(router, agent):
            first = self.cards(self.send('my buffalo died'))['claim_checklist']
            self.assertEqual(first['missing_details'], ['incident_date', 'claim_amount'])
            checklist = self.cards(self.send('two days ago, 40000'))['claim_checklist']
        self.assertEqual(checklist['missing_details'], [])
        self.assertFalse(checklist['ready'])
        self.assertIn('BS-1', agent.seen[0][0].content)  # the policy is in the prompt context

        submit = checklist['urls']['submit']
        early = self.client.post(submit)
        self.assertEqual(early.status_code, 400)

        for doc in checklist['documents']:
            if doc['mandatory']:
                response = self.client.post(checklist['urls']['upload'], {'code': doc['code'], 'file': photo()})
                self.assertEqual(response.status_code, 201)
        self.assertTrue(response.json()['checklist']['ready'])

        with self.captureOnCommitCallbacks(execute=True):
            done = self.client.post(submit)
        self.assertEqual(done.json()['checklist']['status'], 'FILED')
        self.assertEqual(Claim.objects.get().status, 'FILED')

    def test_no_tool_can_submit_a_claim(self):
        names = {t.name for intent in ('CLAIM', 'CLAIM_STATUS', 'INFO', 'RECOMMEND', 'AGENT', 'POLICY')
                 for t in build_tools(ToolContext(user=self.user), intent)}
        self.assertFalse([n for n in names if 'submit' in n or 'file' in n])

    def save(self, text='', **args):
        ctx = ToolContext(user=self.user, user_text=text)
        return {t.name: t for t in build_tools(ctx, 'CLAIM')}['save_claim_details'].invoke(args), ctx

    def test_the_kind_of_loss_finds_the_policy(self):
        kind = self.policy.product.product_type
        result, _ = self.save('My animal died after a fever', product_type=kind, amount=500)
        self.assertIn('BS-1', result)
        self.assertEqual(Claim.objects.get().description, 'My animal died after a fever')
        self.assertIn('no policy of this kind', self.save(product_type='VEHICLE', amount=5)[0])
        make_policy(self.user, self.policy.product, 'BS-9')
        self.assertNotIn('Which policy', self.save(product_type=kind, amount=600)[0])  # the one already started
        Claim.objects.all().delete()
        self.assertIn('Which policy', self.save(product_type=kind, amount=600)[0])
        self.assertFalse(Claim.objects.exists())

    def test_a_refused_amount_does_not_lose_the_date(self):
        result, _ = self.save(product_type=self.policy.product.product_type, amount=10 ** 9, description='It died of fever',
                              incident_date=timezone.localdate().isoformat())
        self.assertIn('AMOUNT_NOT_SAVED', result)
        claim = Claim.objects.get()
        self.assertEqual((claim.claim_amount, claim.incident_date), (None, timezone.localdate()))

    def test_a_question_does_not_start_a_claim(self):
        result, ctx = self.save('How do I claim for my animal?', product_type=self.policy.product.product_type)
        self.assertIn('NOTHING_SAVED_YET', result)
        self.assertFalse(Claim.objects.exists())
        self.assertEqual([c['type'] for c in ctx.cards], ['claim_process'])

    def test_claim_turns_must_start_with_a_tool(self):
        self.client.force_login(self.user)
        agent = FakeAgent(call('save_claim_details'), 'When did it happen?')
        with fake_llm(FakeRouter({'intent': 'CLAIM'}), agent):
            self.send('my buffalo died')
        self.assertEqual(agent.forced, [True, False])

    def test_an_amount_that_was_only_mentioned_gets_saved(self):
        self.client.force_login(self.user)
        agent = FakeAgent(call('save_claim_details', description='It died of fever'), 'I saved ₹40,000.',
                          call('save_claim_details', amount=40000), 'Saved: ₹40,000.')
        with fake_llm(FakeRouter({'intent': 'CLAIM'}), agent):
            event = self.send('चाळीस हजार रुपये')
        self.assertIn('NOT saved', agent.seen[2][-1].content)
        self.assertEqual((event['text'], Claim.objects.get().claim_amount), ('Saved: ₹40,000.', 40000))

    def test_tools_cannot_reach_another_customer(self):
        other = make_user('ravi')
        claim = Claim.objects.create(policy=self.policy)
        tools = {t.name: t for t in build_tools(ToolContext(user=other), 'CLAIM')}
        self.assertIn('NOT_SAVED', tools['save_claim_details'].invoke({'policy_number': 'BS-1'}))
        self.assertIn('NOT_SAVED', tools['save_claim_details'].invoke({'claim_id': claim.pk, 'amount': 5}))
        tools = {t.name: t for t in build_tools(ToolContext(user=other), 'CLAIM_STATUS')}
        self.assertIn('no such claim', tools['get_claim_checklist'].invoke({'claim_id': claim.pk}))
        self.assertIn('no claims', tools['get_claims'].invoke({}))


class RetrievalTests(TestCase):
    def setUp(self):
        self.crop = make_product('CROP', name='Kisan Plan', description='Protects farmers against hail and flood.')
        make_product('VEHICLE', name='Tractor Shield', description='Protects tractors from theft.')
        FAQ.objects.create(question='What is a premium?', answer='Money paid every year to keep cover active.')
        ingest.sync_all()

    def titles(self, *args, **kwargs):
        return [h.chunk.title for h in retriever.search(*args, **kwargs)]

    def test_keyword_search_ranks_the_right_document_first(self):
        self.assertEqual(self.titles('hail damage to farmers')[0], 'Kisan Plan')
        self.assertEqual(self.titles('What is premium')[0], 'What is a premium?')

    def test_irrelevant_query_returns_nothing(self):
        self.assertEqual(self.titles('cricket world cup score'), [])

    def test_product_type_filter_keeps_general_content(self):
        self.assertNotIn('Tractor Shield', self.titles('protects tractors theft', product_type='CROP'))

    def test_vectors_find_meaning_without_shared_words(self):
        KnowledgeChunk.objects.update(embedding=[0.0, 1.0], embedding_model='m')
        KnowledgeChunk.objects.filter(title='Kisan Plan').update(embedding=[1.0, 0.0])
        KnowledgeChunk.objects.filter(title='Kisan Plan').first().save()  # new version
        with patch.multiple('knowledge.embeddings', available=lambda: True, model_id=lambda: 'm',
                            embed_query=lambda text: [1.0, 0.0]):
            self.assertEqual(self.titles('ओलावृष्टि'), ['Kisan Plan'])

    def test_vectors_from_another_model_are_ignored(self):
        KnowledgeChunk.objects.update(embedding=[1.0], embedding_model='old')
        with patch.multiple('knowledge.embeddings', available=lambda: True, model_id=lambda: 'new',
                            embed_query=lambda text: [1.0]):
            self.assertEqual(self.titles('cricket world cup score'), [])

    def test_unchanged_chunks_keep_their_embedding_and_edits_drop_it(self):
        KnowledgeChunk.objects.update(embedding=[1.0], embedding_model='m')
        ingest.sync_all()
        self.assertFalse(KnowledgeChunk.objects.filter(embedding_model='').exists())
        with self.captureOnCommitCallbacks(execute=True):
            self.crop.base_premium = 1500
            self.crop.save()
        chunk = KnowledgeChunk.objects.get(source_type='product', source_id=str(self.crop.pk))
        self.assertIn('1,500', chunk.text)
        self.assertIsNone(chunk.embedding)

    def test_inactive_product_leaves_the_index(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.crop.is_active = False
            self.crop.save()
        self.assertNotIn('Kisan Plan', self.titles('hail flood farmers'))

    def test_claim_guides_are_indexed(self):
        self.assertIn('Crop Insurance claim process', self.titles('crop claim documents required'))


class SplitTests(SimpleTestCase):
    def test_chunks_cover_the_text_with_overlap(self):
        text = ' '.join(f'Sentence number {i} is here.' for i in range(200))
        chunks = ingest.split_text(text, size=300, overlap=60)
        self.assertTrue(all(len(c) <= 300 for c in chunks))
        for i in range(200):
            self.assertTrue(any(f'number {i} is' in c for c in chunks))

    def test_text_without_spaces_still_ends(self):
        self.assertTrue(ingest.split_text('अ' * 2000, size=300, overlap=60))


class AmountGuardTests(SimpleTestCase):
    def test_amounts(self):
        self.assertEqual(unsupported_amounts('Premium ₹1,200 a year', 'premium 1200.00'), [])
        self.assertEqual(unsupported_amounts('It is Rs. 5000', 'premium 1200'), ['5000'])
        self.assertEqual(unsupported_amounts('प्रीमियम १२०० रुपये', '₹1,200'), [])
        self.assertEqual(unsupported_amounts('You are 35 years old', ''), [])


class RecommendTests(TestCase):
    def setUp(self):
        for kind in ('HEALTH', 'CROP', 'VEHICLE', 'LIFE', 'LIVESTOCK'):
            make_product(kind)

    def names(self, **kwargs):
        return [r['type'] for r in recommend(limit=5, **kwargs)]

    def test_age_limit_is_a_hard_rule(self):
        self.assertEqual(self.names(age=75, occupation='farmer'), [])

    def test_farmer_and_vehicle(self):
        self.assertEqual(self.names(age=40, occupation='Farmer')[0], 'CROP')
        self.assertIn('VEHICLE', self.names(age=40, occupation='driver', owns_vehicle=True))
        self.assertNotIn('VEHICLE', self.names(age=40, occupation='driver', owns_vehicle=False, need='VEHICLE'))

    def test_asked_for_kind_comes_first(self):
        self.assertEqual(self.names(age=40, occupation='teacher', need='LIFE')[0], 'LIFE')


class ChatEndpointTests(ChatCase):
    def test_works_without_any_key(self):
        make_product('CROP', name='Kisan Plan')
        ingest.sync_all()
        with override_settings(LLM_KEYS={}):
            event = self.send('Kisan Plan')
        self.assertIn('Kisan Plan', event['text'])
        self.assertEqual(Message.objects.count(), 2)

    def test_without_a_model_other_languages_go_through_translation(self):
        make_product('CROP', name='Kisan Plan')
        ingest.sync_all()
        words = {('किसान प्लान?', 'hi', 'en'): 'Kisan Plan?'}
        with override_settings(LLM_KEYS={}), patch(
                'speech.services.translate', side_effect=lambda *a: words.get(a, 'अनुवाद')):
            self.assertIn('अनुवाद', self.send('किसान प्लान?', 'hi')['text'])

    def test_bad_input(self):
        for body in ('{}', 'not json', '[]', json.dumps({'message': ' '}), json.dumps({'message': 'x' * 2000})):
            response = self.client.post(reverse('chat_message'), body, content_type='application/json')
            self.assertEqual(response.status_code, 400, body[:20])
        self.assertEqual(self.client.get(reverse('chat_message')).status_code, 405)

    @override_settings(CHAT_RATE_LIMIT_PER_MINUTE=2, LLM_KEYS={})
    def test_rate_limit(self):
        for _ in range(2):
            self.send('hi')
        response = self.client.post(reverse('chat_message'), json.dumps({'message': 'hi'}), content_type='application/json')
        self.assertEqual(response.status_code, 429)

    @override_settings(LLM_KEYS={})
    def test_login_keeps_the_chat_but_accounts_never_share_one(self):
        self.send('hello')
        guest = Conversation.objects.get()
        session = self.client.session
        session['conversation_id'] = str(guest.pk)
        session.save()
        first, second = make_user('a'), make_user('b')
        self.client.force_login(first)
        session = self.client.session
        session['conversation_id'] = str(guest.pk)
        session.save()
        self.send('hello')
        self.assertEqual(Conversation.objects.get(pk=guest.pk).user, first)

        self.client.force_login(second)
        session = self.client.session
        session['conversation_id'] = str(guest.pk)
        session.save()
        self.send('hello')
        self.assertEqual(guest.messages.count(), 4)
        self.assertEqual(Conversation.objects.filter(user=second).count(), 1)

    @override_settings(LLM_KEYS={})
    def test_history_is_private_to_the_visitor(self):
        self.assertEqual(self.client.get(reverse('chat_history')).json(), {'messages': []})
        self.send('hello')
        self.assertEqual([m['role'] for m in self.client.get(reverse('chat_history')).json()['messages']], ['user', 'assistant'])
        guest = Conversation.objects.get()
        guest.user = make_user('owner')
        guest.save()
        self.assertEqual(self.client.get(reverse('chat_history')).json(), {'messages': []})
        self.client.post(reverse('chat_reset'))
        self.assertNotIn('conversation_id', self.client.session)

    def test_language_setting(self):
        url = reverse('set_language')
        self.assertEqual(self.client.post(url, {'language': 'od'}, content_type='application/json').status_code, 200)
        self.assertEqual(self.client.post(url, {'language': 'fr'}, content_type='application/json').status_code, 400)
        self.assertEqual(self.client.get(reverse('config')).json()['language'], 'od')

    @override_settings(LLM_KEYS={})
    def test_find_agents_fallback(self):
        Agent.objects.create(name='Sunita', location='Pune', languages='Marathi', phone_number='1')
        self.assertEqual(self.cards(self.send('talk to an agent'))['agents'][0]['name'], 'Sunita')
