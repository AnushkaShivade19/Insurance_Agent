import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

from django.test import SimpleTestCase, override_settings
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import tool

from chatbot.agent.graph import Understanding
from core import llm
from core.providers import find_keys


class KeyTests(SimpleTestCase):
    def test_the_key_decides_the_provider(self):
        for key, name in (('gsk_x', 'groq'), ('AIzax', 'gemini'), ('AQ.x', 'gemini'), ('sk-ant-x', 'anthropic'),
                          ('sk-or-x', 'openrouter'), ('sk-proj-x', 'openai')):
            self.assertEqual(find_keys({'LLM_API_KEY': key}), {name: key})

    def test_a_key_in_the_wrong_variable_never_reaches_the_wrong_provider(self):
        self.assertEqual(find_keys({'GEMINI_API_KEY': 'gsk_x'}), {'groq': 'gsk_x'})

    def test_several_keys_and_unknown_keys(self):
        self.assertEqual(list(find_keys({'LLM_API_KEY': 'AIzax, gsk_x'})), ['groq', 'gemini'])
        self.assertEqual(find_keys({'GROQ_API_KEY': 'odd'}), {'groq': 'odd'})
        self.assertEqual(find_keys({'LLM_API_KEY': 'odd'}), {})
        self.assertEqual(find_keys({'LLM_API_KEY': 'odd'}, 'mistral/large'), {'mistral': 'odd'})
        self.assertEqual(find_keys({'LLM_API_KEY': '', 'GROQ_API_KEY': None}), {})

    def test_models(self):
        with override_settings(LLM_KEYS={'groq': 'g', 'gemini': 'm'}, LLM_AGENT_MODEL='', LLM_ROUTER_MODEL=''):
            self.assertEqual([m.split('/')[0] for m, _ in llm.models('agent')], ['groq', 'gemini'])
        with override_settings(LLM_KEYS={'groq': 'g'}, LLM_AGENT_MODEL='groq/qwen/qwen3.8-27b'):
            self.assertEqual(llm.models('agent')[0], ('groq/qwen/qwen3.8-27b', 'g'))
        with override_settings(LLM_KEYS={'openai': 'o'}, LLM_AGENT_MODEL='', LLM_ROUTER_MODEL=''):
            self.assertFalse(llm.available())
        with override_settings(LLM_KEYS={'groq': 'g'}, LLM_AGENT_MODEL='openai/gpt-x', LLM_ROUTER_MODEL=''):
            self.assertTrue(all(m.startswith('groq/') for m, _ in llm.models('agent')))


class Groq(BaseHTTPRequestHandler):
    """Answers like Groq. The first listed failures come first."""
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        self.server.seen.append((self.headers['Authorization'], body))
        status, message = self.server.replies.pop(0)
        data = {'id': 'x', 'object': 'chat.completion', 'created': 1, 'model': body['model'], 'service_tier': 'on_demand',
                'choices': [{'index': 0, 'finish_reason': 'stop', 'message': {'role': 'assistant', **message}}],
                'usage': {'prompt_tokens': 1, 'completion_tokens': 1, 'total_tokens': 2}} if status == 200 else {
                'error': {'message': 'limit', 'type': 'tokens', 'code': 'rate_limit_exceeded'}}
        raw = json.dumps(data).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *args):
        pass


@override_settings(LLM_KEYS={'groq': 'gsk_test'}, LLM_AGENT_MODEL='', LLM_ROUTER_MODEL='')
class GroqWireTests(SimpleTestCase):
    """What LiteLLM really sends, checked against a local server."""
    def setUp(self):
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Groq)
        self.server.seen, self.server.replies = [], []
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        patcher = patch.dict('os.environ', {'GROQ_API_BASE': f'http://127.0.0.1:{self.server.server_port}'})
        patcher.start()
        self.addCleanup(patcher.stop)
        llm.chat_model.cache_clear()
        self.addCleanup(llm.chat_model.cache_clear)

    def test_understanding_is_a_strict_schema(self):
        self.server.replies = [(200, {'content': json.dumps({'intent': 'CLAIM', 'language': 'hi', 'search_query': 'q', 'questions': ['q'], 'product_type': '', 'insurer': ''})})]
        result = llm.router_llm().with_structured_output(Understanding).invoke([HumanMessage('x')])
        self.assertEqual((result.intent, result.language), ('CLAIM', 'hi'))
        auth, body = self.server.seen[0]
        self.assertEqual((auth, body['model']), ('Bearer gsk_test', 'openai/gpt-oss-20b'))
        schema = body['response_format']['json_schema']
        self.assertTrue(schema['strict'])
        self.assertEqual(sorted(schema['schema']['required']), ['insurer', 'intent', 'language', 'product_type', 'questions', 'search_query'])
        self.assertFalse(schema['schema']['additionalProperties'])

    def test_tools_and_the_backup_model_after_a_rate_limit(self):
        @tool
        def find(query: str) -> str:
            """Search."""

        call = {'id': 'c1', 'type': 'function', 'function': {'name': 'find', 'arguments': '{"query": "crop"}'}}
        self.server.replies = [(429, {}), (200, {'content': '', 'tool_calls': [call]})]
        history = [SystemMessage('s'), HumanMessage('a'), AIMessage('', tool_calls=[{'name': 'find', 'args': {'query': 'x'}, 'id': 'c0'}]),
                   ToolMessage('result', tool_call_id='c0', name='find')]
        reply = llm.agent_with_tools([find]).invoke(history)
        self.assertEqual(reply.tool_calls[0]['args'], {'query': 'crop'})
        self.assertEqual([b['model'] for _, b in self.server.seen], ['openai/gpt-oss-120b', 'qwen/qwen3.8-27b'])
        body = self.server.seen[0][1]
        self.assertEqual(body['tools'][0]['function']['name'], 'find')
        self.assertEqual([m['role'] for m in body['messages']], ['system', 'user', 'assistant', 'tool'])
        self.assertEqual(body['reasoning_effort'], 'low')
