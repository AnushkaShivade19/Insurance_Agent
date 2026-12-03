import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from './client';
import type { ClaimDetail, ClaimGuide, Dashboard, Policy, Product, RealPolicy, RealPolicyRow, User } from '@shared/types';

export const ME = ['me'];

export function useMe() {
  return useQuery({
    queryKey: ME,
    queryFn: async () => (await api.get<{ user: User | null }>('/api/me/')).user,
    staleTime: 5 * 60_000,
  });
}

/** Sign in, register, sign out and profile all answer with the user. */
export function useAccount<T>(path: string, method: 'post' | 'patch' = 'post') {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (data: T) => api[method]<{ user: User | null }>(path, data),
    onSuccess: ({ user }) => {
      const before = client.getQueryData<User | null>(ME);
      if (before?.id !== user?.id) {
        client.removeQueries({ predicate: (query) => query.queryKey[0] !== 'me' && query.queryKey[0] !== 'config' });
      }
      client.setQueryData(ME, user);
    },
  });
}

export const useProducts = (language: string, category = '') =>
  useQuery({
    queryKey: ['products', language, category],
    queryFn: () => api.get<Product[]>(`/api/products/?lang=${language}${category && `&category=${category}`}`),
  });

export const useProduct = (id: string, language: string) =>
  useQuery({ queryKey: ['product', id, language], queryFn: () => api.get<Product>(`/api/products/${id}/?lang=${language}`) });

/** Real policies of insurers and government schemes, with summaries in the language asked for. */
export const useRealPolicies = (language: string) =>
  useQuery({ queryKey: ['real-policies', language], queryFn: () => api.get<RealPolicyRow[]>(`/api/real-policies/?lang=${language}`), staleTime: 60 * 60_000 });

export const useRealPolicy = (id: string, language: string) =>
  useQuery({ queryKey: ['real-policy', id, language], queryFn: () => api.get<RealPolicy>(`/api/real-policies/${id}/?lang=${language}`), staleTime: 60 * 60_000 });

/** Product names come back in the language's script, so each language is its own entry. */
export const useDashboard = (language: string) =>
  useQuery({ queryKey: ['dashboard', language], queryFn: () => api.get<Dashboard>(`/api/dashboard/?lang=${language}`) });

export const useClaimablePolicies = () =>
  useQuery({ queryKey: ['claimable-policies'], queryFn: () => api.get<Policy[]>('/api/claimable-policies/') });

export const useClaim = (id: string, language: string) =>
  useQuery({ queryKey: ['claim', id, language], queryFn: () => api.get<ClaimDetail>(`/api/claims/${id}/?lang=${language}`) });

export const useClaimGuide = (type: string, language: string) =>
  useQuery({
    queryKey: ['claim-guide', type, language],
    queryFn: () => api.get<ClaimGuide>(`/api/claim-guides/${type}/?lang=${language}`),
    enabled: !!type,
  });
