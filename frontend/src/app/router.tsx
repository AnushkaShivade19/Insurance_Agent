import { lazy, Suspense } from 'react';
import { createBrowserRouter, Navigate, Outlet, useLocation, useParams } from 'react-router';
import { Loading } from '../ui';
import { useApp } from './AppProvider';
import { Layout } from './Layout';
import { NotFound, RouteError } from './RouteError';

// Each screen is its own file, so a phone downloads only what it opens.
const Home = lazy(() => import('../features/home/HomePage'));
const Policies = lazy(() => import('../features/policies/PoliciesPage'));
const Policy = lazy(() => import('../features/policies/PolicyPage'));
const Plan = lazy(() => import('../features/plans/PlanPage'));
const Sakhi = lazy(() => import('../features/sakhi/SakhiPage'));
const Account = lazy(() => import('../features/account/AccountPage'));
const Claims = lazy(() => import('../features/claims/ClaimsPage'));
const NewClaim = lazy(() => import('../features/claims/NewClaimPage'));
const ClaimPage = lazy(() => import('../features/claims/ClaimPage'));

function RequireLogin() {
  const { user } = useApp();
  const { pathname, search } = useLocation();
  if (!user) return <Navigate to={`/me?next=${encodeURIComponent(pathname + search)}`} replace />;
  return <Outlet />;
}

function Shell() {
  return (
    <Layout>
      <Suspense fallback={<Loading />}><Outlet /></Suspense>
    </Layout>
  );
}

/** Addresses from before, still in old links, answers and the knowledge base. */
function Moved({ to }: { to: string }) {
  const { search } = useLocation();
  return <Navigate to={`${to}${search}`} replace />;
}
function MovedPlan() {
  const { id = '' } = useParams();
  return <Navigate to={`/plans/${id}`} replace />;
}

export const router = createBrowserRouter([
  {
    element: <Shell />,
    errorElement: <RouteError />,
    children: [
      { path: '/', element: <Home /> },
      { path: '/policies', element: <Policies /> },
      { path: '/policies/:id', element: <Policy /> },
      { path: '/plans/:id', element: <Plan /> },
      { path: '/sakhi', element: <Sakhi /> },
      { path: '/me', element: <Account /> },
      {
        element: <RequireLogin />,
        children: [
          { path: '/claims', element: <Claims /> },
          { path: '/claims/new', element: <NewClaim /> },
          { path: '/claims/:id', element: <ClaimPage /> },
        ],
      },
      { path: '/products', element: <Moved to="/policies" /> },
      { path: '/products/:id', element: <MovedPlan /> },
      { path: '/library', element: <Moved to="/policies" /> },
      { path: '/learn', element: <Moved to="/sakhi" /> },
      { path: '/agents', element: <Moved to="/sakhi" /> },
      { path: '/chat', element: <Moved to="/sakhi" /> },
      { path: '/login', element: <Moved to="/me" /> },
      { path: '/register', element: <Moved to="/me" /> },
      { path: '/dashboard', element: <Moved to="/me" /> },
      { path: '/profile', element: <Moved to="/me" /> },
      { path: '*', element: <NotFound /> },
    ],
  },
]);
