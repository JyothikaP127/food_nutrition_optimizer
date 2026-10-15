import { Link } from 'react-router'
import { Container } from '../ui/Container'
import { ApiStatus } from './ApiStatus'
import { Logo } from './Logo'
import { NAV_ITEMS } from './navigation'

const CURRENT_YEAR = new Date().getFullYear()

export function Footer() {
  return (
    <footer className="mt-auto bg-herb-900 text-herb-100">
      <Container className="grid gap-10 py-12 md:grid-cols-[2fr_1fr_1fr]">
        <div>
          <Logo tone="light" />
          <p className="mt-4 max-w-sm text-sm leading-relaxed text-herb-100">
            Cook with what you have, understand what you eat and plan your week, all in one place.
          </p>
        </div>

        <nav aria-label="Footer">
          <h2 className="text-sm font-semibold tracking-wide text-white uppercase">Explore</h2>
          <ul className="mt-4 space-y-2.5 text-sm">
            {NAV_ITEMS.map((item) => (
              <li key={item.to}>
                <Link to={item.to} className="text-herb-100 hover:text-white hover:underline">
                  {item.label}
                </Link>
              </li>
            ))}
            <li>
              <Link to="/data-sources" className="text-herb-100 hover:text-white hover:underline">
                Data sources
              </Link>
            </li>
          </ul>
        </nav>

        <div>
          <h2 className="text-sm font-semibold tracking-wide text-white uppercase">Status</h2>
          <div className="mt-4">
            <ApiStatus />
          </div>
        </div>
      </Container>

      <div className="border-t border-herb-800">
        <Container className="flex flex-col gap-2 py-6 text-xs text-herb-200 sm:flex-row sm:justify-between">
          <p>© {CURRENT_YEAR} Food Intelligence</p>
          <p>Nutrition information is general guidance, not medical advice.</p>
        </Container>
      </div>
    </footer>
  )
}
