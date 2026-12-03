import * as matchers from '@testing-library/jest-dom/matchers';
import { cleanup, configure } from '@testing-library/react';

// Extending the global expect works even when a Windows terminal opened at e:\ (not E:\) loads vitest twice.
expect.extend(matchers);
configure({ asyncUtilTimeout: 8000 });
afterEach(cleanup);
