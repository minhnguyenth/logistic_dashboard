import '@testing-library/jest-dom/vitest'

import { cleanup } from '@testing-library/react'
import { afterEach } from 'vitest'

// Testing Library registers auto-cleanup only when Vitest globals are enabled.
// Globals are off here, so unmount explicitly or renders accumulate in the DOM.
afterEach(cleanup)
