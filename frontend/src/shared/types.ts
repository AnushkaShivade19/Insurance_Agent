/** `hears` and `speaks`: the server can turn speech into text, and text into speech, in this language. */
export interface Language { code: string; name: string; native: string; speech: string; rtl?: boolean; hears?: boolean; speaks?: boolean }
export type ProductType = 'HEALTH' | 'LIFE' | 'VEHICLE' | 'CROP' | 'PROPERTY' | 'LIVESTOCK';

export interface Config {
  language: string;
  languages: Language[];
  greetings: Record<string, string>;
  suggestions: Record<string, string[]>;
  product_types: { code: ProductType; name: string }[];
  server_speech: boolean;
  google_login: boolean;
  max_upload_bytes: number;
  max_message_chars: number;
}

export interface Profile {
  phone_number: string | null;
  date_of_birth: string | null;
  gender: string;
  address: string | null;
  city: string | null;
  state: string | null;
  pincode: string | null;
  is_kyc_verified: boolean;
}
export interface User {
  id: number; username: string; name: string; first_name: string; last_name: string;
  email: string; is_staff: boolean; profile: Profile;
}

export interface Product {
  id: number; name: string; product_type: ProductType; type_label: string; description: string; features: string[];
  base_premium: number; coverage_amount: number; min_entry_age: number; max_entry_age: number; icon: string; brochure: string;
}
export interface Policy {
  id: number; policy_number: string; product_name: string; product_type: ProductType; status: string; status_label: string;
  start_date: string; expiry_date: string; premium_amount: number; sum_assured: number; is_due_for_renewal: boolean;
  /** Days until the policy ends; negative once it has ended. */
  days_left: number; can_renew: boolean; premium_frequency: string; next_payment_due_date: string | null;
  nominee_name: string; nominee_relation: string; nominee_age: number;
}
/** A policy as the assistant lists it after a voice request. */
export interface MyPolicyRow {
  id: number; policy_number: string; product: string; product_type: ProductType; status: string; status_label: string;
  expiry_date: string; days_left: number; can_renew: boolean; sum_assured: number; premium: number; nominee: string;
}
export interface Agent {
  id: number; name: string; photo: string; location: string; state: string; specialization: string; languages: string;
  phone_number: string; experience_years: number; rating: number; is_verified: boolean;
}
export interface ClaimSummary {
  id: number; policy_number: string; product_name: string; product_type: ProductType; status: ClaimStatus; status_label: string;
  claim_amount: number | null; incident_date: string | null; date_filed: string; submitted_at: string | null;
}
export interface Dashboard {
  policies: Policy[]; claims: ClaimSummary[]; agents: Agent[]; active_count: number; total_coverage: number;
}
export interface Knowledge {
  faqs: { id: number; question: string; answer: string; category: string }[];
  articles: { id: number; title: string; content: string; image: string; publication_date: string }[];
}

export type ClaimStatus = 'DRAFT' | 'FILED' | 'IN_REVIEW' | 'MORE_INFO' | 'APPROVED' | 'REJECTED';
export interface ClaimFile { id: number; name: string; status: 'NOT_CHECKED' | 'OK' | 'PROBLEM'; note: string; url: string }
export interface ClaimDocument { code: string; name: string; help: string; mandatory: boolean; files: ClaimFile[] }
export interface Assessment {
  verdict: 'PAYABLE' | 'NOT_PAYABLE' | 'MORE_INFO' | 'PERSON'; estimate: string; summary: string; complete: boolean; created_at: string; missing: string[];
  checks: { code: string; status: 'pass' | 'fail' | 'ask'; detail: string }[];
  clauses: { effect: 'covers' | 'excludes' | 'condition'; quote: string; title: string; page: number; url: string }[];
}
export interface Checklist {
  claim_id: number; policy_number: string; product: string; status: ClaimStatus; status_label: string; editable: boolean;
  amount: string; incident_date: string; documents: ClaimDocument[]; missing_documents: string[]; missing_details: string[];
  ready: boolean; admin_note: string; ai_consent: boolean; assessment: Assessment | null;
  urls: { detail: string; upload: string; submit: string; assess: string };
}
export interface ClaimDetail { checklist: Checklist; description: string; submitted_at: string | null; steps: string[]; error?: string }
export interface ClaimGuide {
  product_type: ProductType; label: string; steps: string[];
  documents: { code: string; name: string; help: string; mandatory: boolean }[];
}

/* ------------------------------------------------------------------ chat */
export interface PolicyMatch {
  id: number; name: string; type?: ProductType; type_label: string; premium: string; coverage: string; reasons: string[]; reason_codes?: string[]; url: string;
}
export interface ClaimRow {
  claim_id: number; policy_number: string; product: string; status: ClaimStatus; status_label: string; note_from_team: string; url: string;
}
export interface PolicyDocument {
  slug: string; title: string; insurer: string; product_type: ProductType | ''; type_label: string; kind: string; uin: string;
  source_url: string; pages: number;
}
/** `kind`: brochure, wordings, prospectus, cis, rules or guidelines. */
export interface PolicyDocumentRow { title: string; insurer: string; product_type?: ProductType | ''; type_label: string; kind?: string; uin: string; page: number; url: string }
export interface AgentRow { name: string; location: string; languages: string; specialization: string; phone: string }
export type ChatCard =
  | { type: 'policies'; data: PolicyMatch[] }
  | { type: 'claim_process'; data: ClaimGuide }
  | { type: 'claim_checklist'; data: Checklist }
  | { type: 'claims'; data: ClaimRow[] }
  | { type: 'agents'; data: AgentRow[] }
  | { type: 'policy_documents'; data: PolicyDocumentRow[] }
  | { type: 'my_policies'; data: MyPolicyRow[] }
  | { type: 'login'; data: { url: string } };

export type ChatEvent =
  | { type: 'status'; stage: 'thinking' | 'searching' | 'checking' | 'translating' }
  | {
      type: 'final'; id: number; text: string; language: string; intent: string; cards: ChatCard[];
      sources: { title: string; url: string }[]; suggestions: string[];
    };
export type FinalEvent = Extract<ChatEvent, { type: 'final' }>;

/** A real policy of an insurer or a government scheme, from the policy library. */
export interface RealPolicyRow { id: string; name: string; insurer: string; name_en?: string; insurer_en?: string; product_type: ProductType; kinds: string[]; summary: string }
export interface RealPolicyText { summary: string; covers: string[]; not_covered: string[]; who: string; language: string }
export interface RealPolicy {
  id: string; name: string; insurer: string; name_en?: string; insurer_en?: string; product_type: ProductType;
  documents: { slug: string; title: string; kind: string; pages: number; url: string; uin: string }[];
  /** null until the summary is written. `language` is "en" while the chosen language has no translation yet. */
  text: RealPolicyText | null;
}
