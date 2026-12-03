import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { api, ApiError } from './api/client';
import type { Checklist, ClaimDetail, Config } from '@shared/types';
import { AppProvider } from './app/AppProvider';
import { Card } from './features/chat/Cards';
import SakhiPage from './features/sakhi/SakhiPage';
import { RichText } from './features/chat/RichText';
import Policies from './features/policies/PoliciesPage';
import { readLines } from '@shared/stream';
import { ClaimChecklist } from './features/claims/ClaimChecklist';
import { rupees, safePath } from '@shared/format';
import { MESSAGES, translate } from '@shared/messages';
import { encodeWav } from './lib/speech';

const CONFIG: Config = {
  language: 'en',
  languages: [{ code: 'en', name: 'English', native: 'English', speech: 'en-IN' }, { code: 'hi', name: 'Hindi', native: 'हिन्दी', speech: 'hi-IN' }],
  greetings: { en: 'Namaste!', hi: 'नमस्ते!' },
  suggestions: { en: ['Find a policy'], hi: ['पॉलिसी बताइए'] },
  product_types: [{ code: 'LIVESTOCK', name: 'Livestock Insurance' }, { code: 'PROPERTY', name: 'Property Insurance' }], server_speech: false, google_login: false, max_upload_bytes: 1, max_message_chars: 1500,
};

type Handler = (init: RequestInit) => Response;
let routes: Record<string, Handler>;
let calls: { path: string; init: RequestInit }[];

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });

beforeEach(() => {
  calls = [];
  routes = {
    'GET /api/config/': () => json(CONFIG),
    'GET /api/me/': () => json({ user: null }),
    'GET /api/chat/history/': () => json({ messages: [] }),
    'POST /api/language/': () => json({}),
    'POST /api/speech/synthesize/': () => json({ error: 'unavailable' }, 503),
  };
  document.cookie = 'csrftoken=token-1';
  window.HTMLElement.prototype.scrollTo = () => {};
  vi.stubGlobal('fetch', vi.fn(async (path: string, init: RequestInit = {}) => {
    calls.push({ path, init });
    const handler = routes[`${init.method ?? 'GET'} ${path}`];
    if (!handler) throw new TypeError(`no route ${init.method} ${path}`);
    return handler(init);
  }));
});

function show(node: React.ReactNode, path = '/') {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}><AppProvider><MemoryRouter initialEntries={[path]}>{node}</MemoryRouter></AppProvider></QueryClientProvider>);
}

describe('api client', () => {
  it('sends the CSRF token on changes only', async () => {
    routes['GET /x'] = routes['POST /x'] = () => json({});
    await api.get('/x');
    await api.post('/x', { a: 1 });
    const token = (i: number) => new Headers(calls[i]!.init.headers).get('X-CSRFToken');
    expect([token(0), token(1)]).toEqual([null, 'token-1']);
  });

  it('keeps the field errors, and reports a lost network as status 0', async () => {
    routes['POST /x'] = () => json({ error: 'Bad', fields: { email: 'Taken' } }, 400);
    await expect(api.post('/x')).rejects.toMatchObject({ status: 400, message: 'Bad', fields: { email: 'Taken' } });
    await expect(api.get('/none')).rejects.toBeInstanceOf(ApiError);
    await expect(api.get('/none')).rejects.toMatchObject({ status: 0 });
  });
});

describe('stream', () => {
  it('rebuilds lines and Hindi letters cut anywhere', async () => {
    const bytes = new TextEncoder().encode('{"type":"status","stage":"thinking"}\n{"type":"final","text":"नमस्ते"}\n');
    const body = new ReadableStream<Uint8Array>({
      start(controller) { for (const byte of bytes) controller.enqueue(new Uint8Array([byte])); controller.close(); },
    });
    const events = [];
    for await (const event of readLines(body)) events.push(event);
    expect(events).toEqual([{ type: 'status', stage: 'thinking' }, { type: 'final', text: 'नमस्ते' }]);
  });
});

describe('RichText', () => {
  it('shows lists and bold, and treats HTML as plain text', () => {
    const { container } = render(<RichText text={'**Bring** these:\n- photo\n- bill\n1. first\n<img src=x onerror=alert(1)>'} />);
    expect(container.querySelector('strong')).toHaveTextContent('Bring');
    expect(container.querySelectorAll('li')).toHaveLength(3);
    expect(container.querySelector('img')).toBeNull();
    expect(container).toHaveTextContent('<img src=x');
  });
});

describe('helpers', () => {
  it('follows only paths on this site', () => {
    expect(['/chat', '//evil.example', '/\\evil.example', 'https://evil.example', '', null].map((p) => safePath(p, '/home')))
      .toEqual(['/chat', '/home', '/home', '/home', '/home', '/home']);
  });
  it('formats rupees the Indian way', () => expect(rupees('150000.00')).toBe('₹1,50,000'));
  it('falls back to English', () => {
    expect(translate('mr', 'claims')).toBe('क्लेम');
    expect(translate('ta', 'claims')).toBe('Claims');
  });
  it('has Hindi and Marathi for everything customers see', () => {
    for (const code of ['hi', 'mr']) {
      expect(Object.keys(MESSAGES.en!).filter((key) => key !== 'staff' && !(key in MESSAGES[code]!))).toEqual([]);
    }
  });
  it('writes a valid WAV header', async () => {
    const buffer = await new Promise<ArrayBuffer>((resolve) => {
      const reader = new FileReader(); // jsdom's Blob has no arrayBuffer()
      reader.onload = () => resolve(reader.result as ArrayBuffer);
      reader.readAsArrayBuffer(encodeWav(new Float32Array([0, 1, -1])));
    });
    const view = new DataView(buffer);
    expect([view.byteLength, view.getUint32(24, true), view.getInt16(46, true)]).toEqual([50, 16000, 32767]);
  });
});

const checklist = (change: Partial<Checklist> = {}): Checklist => ({
  claim_id: 7, policy_number: 'BS-1', product: 'Kisan Plan', status: 'DRAFT', status_label: 'Draft', editable: true, amount: '500', incident_date: '2026-01-01',
  documents: [{ code: 'id-proof', name: 'Identity proof', help: 'Aadhaar', mandatory: true, files: [] }],
  missing_documents: ['Identity proof'], missing_details: [], ready: false, admin_note: '', ai_consent: false, assessment: null,
  urls: { detail: '/claims/7', upload: '/api/claims/7/documents/', submit: '/api/claims/7/submit/', assess: '/api/claims/7/assessment/' }, ...change,
});
const detail = (change: Partial<Checklist> = {}, error?: string): ClaimDetail => ({ checklist: checklist(change), description: '', submitted_at: null, steps: [], error });
const withFile = checklist().documents.map((d) => ({ ...d, files: [{ id: 1, name: 'a.jpg', status: 'OK' as const, note: '', url: '/api/claim-documents/1/' }] }));

describe('claim checklist', () => {
  it('uploads, asks before submitting, then locks', async () => {
    routes['POST /api/claims/7/documents/'] = () => json(detail({ documents: withFile, missing_documents: [], ready: true }), 201);
    routes['POST /api/claims/7/submit/'] = () => json(detail({ documents: withFile, status: 'FILED', status_label: 'Filed', editable: false }));
    const submitted = vi.fn();
    show(<ClaimChecklist initial={checklist()} onSubmitted={submitted} />);
    expect(screen.queryByText('Submit claim')).not.toBeInTheDocument();
    await userEvent.upload(await screen.findByLabelText('Upload Identity proof'), new File(['x'], 'a.jpg', { type: 'image/jpeg' }));
    await userEvent.click(await screen.findByText('Submit claim'));
    expect(calls.some((c) => c.path.endsWith('/submit/'))).toBe(false);
    await userEvent.click(screen.getByText('Yes, submit'));
    expect(await screen.findByText('Filed')).toBeInTheDocument();
    expect(submitted).toHaveBeenCalledWith(7);
    expect(screen.queryByLabelText(/Upload/)).not.toBeInTheDocument();
  });

  it('shows why an upload was refused and keeps the claim', async () => {
    routes['POST /api/claims/7/documents/'] = () => json(detail({}, 'The file is too large.'), 400);
    show(<ClaimChecklist initial={checklist()} />);
    await userEvent.upload(await screen.findByLabelText('Upload Identity proof'), new File(['x'], 'a.jpg', { type: 'image/jpeg' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('too large');
    expect(screen.getByText('Identity proof')).toBeInTheDocument();
  });
});

describe('first opinion', () => {
  const opinion = {
    verdict: 'PAYABLE' as const, estimate: '40000.00', summary: 'Death by disease is included.', complete: true, created_at: '', missing: [],
    checks: [{ code: 'in_force', status: 'pass' as const, detail: 'Cover runs all year.' }, { code: 'same_person', status: 'ask' as const, detail: 'Another name.' }],
    clauses: [{ effect: 'covers' as const, quote: 'shall pay for the death', title: 'Acme', page: 3, url: 'https://acme.example/a.pdf#page=3' }],
  };

  it('sends consent only when the box is ticked', async () => {
    routes['POST /api/claims/7/assessment/?lang=en'] = () => json(detail({ assessment: opinion }));
    show(<ClaimChecklist initial={checklist()} />);
    await userEvent.click(await screen.findByText('Check my claim'));
    expect(await screen.findByText('Likely payable')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('checkbox'));
    await userEvent.click(screen.getByText('Check again'));
    const bodies = calls.filter((c) => c.path.includes('/assessment/')).map((c) => JSON.parse(String(c.init.body)));
    expect(bodies).toEqual([{ consent: false }, { consent: true }]);
  });

  it('shows the reasons, the clause and who decides', async () => {
    show(<ClaimChecklist initial={checklist({ assessment: opinion, ai_consent: true })} />);
    expect(await screen.findByText(/up to ₹40,000/)).toBeInTheDocument();
    expect(screen.getByText('Policy in force.')).toBeInTheDocument();
    expect(screen.getByText('page 3')).toHaveAttribute('href', 'https://acme.example/a.pdf#page=3');
    expect(screen.getByText(/A person makes the decision/)).toBeInTheDocument();
    expect(screen.queryByRole('checkbox')).not.toBeInTheDocument();
  });
});

describe('policy documents', () => {
  it('groups real policies by kind and filters them by words', async () => {
    const row = (change: object) => ({ id: 'acme-cattle', name: 'Cattle Insurance', insurer: 'Acme', product_type: 'LIVESTOCK', kinds: ['wordings'], summary: '', ...change });
    routes['GET /api/real-policies/?lang=en'] = () => json([row({}), row({ id: 'best-home', name: 'Home Insurance', insurer: 'Best', product_type: 'PROPERTY', kinds: ['brochure'] })]);
    show(<Policies />, '/policies');
    expect(await screen.findByText('Home Insurance')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Cattle Insurance/ })).toHaveAttribute('href', '/policies/acme-cattle');
    await userEvent.type(screen.getByLabelText('Search by insurer or policy'), 'acme cattle');
    expect(screen.queryByText('Home Insurance')).not.toBeInTheDocument();
    expect(screen.getByText('Cattle Insurance')).toBeInTheDocument();
  });

  it('shows a cited document with its page', async () => {
    show(<Card card={{ type: 'policy_documents', data: [{ title: 'Cattle Insurance', insurer: 'Acme', type_label: 'Livestock', uin: 'U1', page: 3, url: 'https://acme.example/a.pdf#page=3' }] }} onSubmitted={() => {}} />);
    const link = await screen.findByRole('link');
    expect(link).toHaveAttribute('href', 'https://acme.example/a.pdf#page=3');
    expect(link).toHaveTextContent('page 3');
    expect(screen.getByText(/not sold here/)).toBeInTheDocument();
  });
});

describe('chat', () => {
  const answer = (event: object): Handler => () =>
    new Response(`${JSON.stringify({ type: 'status', stage: 'searching' })}\n${JSON.stringify({ type: 'final', id: 1, text: 'Hello', language: 'en', intent: 'INFO', cards: [], sources: [], suggestions: [], ...event })}\n`);

  it('asks the question another page sent, once', async () => {
    routes['POST /api/chat/messages/'] = answer({ text: 'A premium is a payment.' });
    show(<SakhiPage />, '/sakhi?ask=premium');
    expect(await screen.findByText('A premium is a payment.')).toBeInTheDocument();
    expect(calls.filter((c) => c.path === '/api/chat/messages/')).toHaveLength(1);
  });

  it('shows cards, and an error the user can act on when the network is gone', async () => {
    routes['POST /api/chat/messages/'] = answer({ cards: [{ type: 'login', data: { url: 'https://evil.example' } }] });
    show(<SakhiPage />, '/sakhi');
    const box = await screen.findByLabelText('Ask BimaSakhi');
    await userEvent.type(box, 'claim{Enter}');
    expect(await screen.findByText('Log in to continue')).toHaveAttribute('href', '/me?next=/sakhi');
    delete routes['POST /api/chat/messages/'];
    await userEvent.type(box, 'again{Enter}');
    expect(await screen.findByText(/No internet/)).toBeInTheDocument();
  });

  it('restores earlier messages', async () => {
    routes['GET /api/chat/history/'] = () => json({ messages: [{ id: 1, role: 'user', text: 'old question' }, { id: 2, role: 'assistant', text: 'old answer' }] });
    show(<SakhiPage />, '/sakhi');
    expect(await screen.findByText('old answer')).toBeInTheDocument();
  });

  it('renders an agent card with a phone link', async () => {
    show(<Card card={{ type: 'agents', data: [{ name: 'Asha', location: 'Pune', languages: 'Hindi', specialization: 'Crop', phone: '+91 90000 12345' }] }} onSubmitted={() => {}} />);
    await waitFor(() => expect(screen.getByRole('link')).toHaveAttribute('href', 'tel:+919000012345'));
  });
});
