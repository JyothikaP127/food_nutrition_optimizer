import { Suspense } from 'react'
import { Outlet, ScrollRestoration } from 'react-router'
import { AuthProvider } from '../../lib/auth'
import { PageLoader } from '../ui/States'
import { Footer } from './Footer'
import { Navbar } from './Navbar'

export function AppLayout() {
  return (
    <AuthProvider>
      <div className="flex min-h-screen flex-col">
        <a
          href="#main-content"
          className="sr-only z-50 rounded-full bg-herb-800 px-4 py-2 font-semibold text-white focus:not-sr-only focus:fixed focus:top-3 focus:left-3"
        >
          Skip to main content
        </a>
        <Navbar />
        <main id="main-content" tabIndex={-1} className="flex-1 focus:outline-none">
          <Suspense fallback={<PageLoader />}>
            <Outlet />
          </Suspense>
        </main>
        <Footer />
        <ScrollRestoration />
      </div>
    </AuthProvider>
  )
}
