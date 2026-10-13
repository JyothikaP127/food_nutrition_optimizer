import { useEffect, useState } from 'react'
import { NavLink, useLocation } from 'react-router'
import { useAuth } from '../../lib/authContext'
import { cn } from '../../lib/styles'
import { Container } from '../ui/Container'
import { Icon } from '../ui/Icon'
import { Logo } from './Logo'
import { NAV_ITEMS } from './navigation'

export function Navbar() {
  const [menuOpen, setMenuOpen] = useState(false)
  const location = useLocation()
  const { state: auth } = useAuth()
  const account =
    auth.status === 'signedIn'
      ? { to: '/account', label: 'Account', title: `Signed in as ${auth.email}` }
      : { to: '/sign-in', label: 'Sign in', title: undefined }

  // Close the mobile menu whenever the route changes.
  const [lastPath, setLastPath] = useState(location.pathname)
  if (location.pathname !== lastPath) {
    setLastPath(location.pathname)
    setMenuOpen(false)
  }

  useEffect(() => {
    if (!menuOpen) return
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setMenuOpen(false)
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [menuOpen])

  return (
    <header className="sticky top-0 z-40 border-b border-cream-200 bg-cream-50/90 backdrop-blur-md">
      <Container className="flex h-16 items-center justify-between gap-4">
        <Logo />

        <nav aria-label="Main" className="hidden lg:block">
          <ul className="flex items-center gap-1">
            {NAV_ITEMS.map((item) => (
              <li key={item.to}>
                <NavLink
                  to={item.to}
                  end={item.end}
                  className={({ isActive }) =>
                    cn(
                      'rounded-full px-4 py-2 text-sm font-semibold whitespace-nowrap transition-colors',
                      isActive ? 'bg-herb-800 text-white' : 'text-ink-700 hover:bg-herb-50 hover:text-herb-800',
                    )
                  }
                >
                  {item.label}
                </NavLink>
              </li>
            ))}
            {auth.status !== 'loading' && (
              <li className="ml-2 border-l border-cream-300 pl-3">
                <NavLink
                  to={account.to}
                  title={account.title}
                  className={({ isActive }) =>
                    cn(
                      'flex items-center gap-1.5 rounded-full px-4 py-2 text-sm font-semibold whitespace-nowrap transition-colors',
                      isActive ? 'bg-herb-800 text-white' : 'text-herb-800 ring-1 ring-herb-200 hover:bg-herb-50',
                    )
                  }
                >
                  <Icon name="users" className="h-4 w-4" />
                  {account.label}
                </NavLink>
              </li>
            )}
          </ul>
        </nav>

        <button
          type="button"
          className="inline-flex h-10 w-10 items-center justify-center rounded-full text-ink-800 hover:bg-herb-50 lg:hidden"
          aria-expanded={menuOpen}
          aria-controls="mobile-menu"
          aria-label={menuOpen ? 'Close menu' : 'Open menu'}
          onClick={() => setMenuOpen((open) => !open)}
        >
          <Icon name={menuOpen ? 'x' : 'menu'} className="h-6 w-6" />
        </button>
      </Container>

      {menuOpen && (
        <nav id="mobile-menu" aria-label="Main" className="border-t border-cream-200 bg-cream-50 lg:hidden">
          <Container className="py-3">
            <ul className="flex flex-col gap-1">
              {NAV_ITEMS.map((item) => (
                <li key={item.to}>
                  <NavLink
                    to={item.to}
                    end={item.end}
                    className={({ isActive }) =>
                      cn(
                        'flex items-center gap-3 rounded-xl px-3 py-3 font-semibold',
                        isActive ? 'bg-herb-800 text-white' : 'text-ink-800 hover:bg-herb-50',
                      )
                    }
                  >
                    <Icon name={item.icon} />
                    {item.label}
                  </NavLink>
                </li>
              ))}
              {auth.status !== 'loading' && (
                <li className="mt-1 border-t border-cream-200 pt-2">
                  <NavLink
                    to={account.to}
                    className={({ isActive }) =>
                      cn(
                        'flex items-center gap-3 rounded-xl px-3 py-3 font-semibold',
                        isActive ? 'bg-herb-800 text-white' : 'text-ink-800 hover:bg-herb-50',
                      )
                    }
                  >
                    <Icon name="users" />
                    {account.label}
                  </NavLink>
                </li>
              )}
            </ul>
          </Container>
        </nav>
      )}
    </header>
  )
}
