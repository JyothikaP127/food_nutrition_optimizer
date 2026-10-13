import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { renderRoutes } from '../../test/render'
import { Navbar } from './Navbar'

function renderAt(path: string) {
  return renderRoutes([{ path: '*', element: <Navbar /> }], path)
}

describe('Navbar', () => {
  it('marks the current page for assistive technology', () => {
    renderAt('/nutrition')
    const desktopNav = screen.getAllByRole('navigation', { name: 'Main' })[0]
    expect(desktopNav.querySelector('[aria-current="page"]')).toHaveTextContent('Nutrition')
  })

  it('opens and closes the mobile menu with the button and Escape', async () => {
    const user = userEvent.setup()
    renderAt('/')
    const button = screen.getByRole('button', { name: 'Open menu' })
    expect(button).toHaveAttribute('aria-expanded', 'false')
    await user.click(button)
    expect(button).toHaveAttribute('aria-expanded', 'true')
    expect(button).toHaveAccessibleName('Close menu')
    expect(document.getElementById('mobile-menu')).toBeInTheDocument()
    await user.keyboard('{Escape}')
    expect(document.getElementById('mobile-menu')).toBeNull()
    expect(button).toHaveAttribute('aria-expanded', 'false')
  })

  it('closes the mobile menu after navigating', async () => {
    const user = userEvent.setup()
    renderAt('/')
    await user.click(screen.getByRole('button', { name: 'Open menu' }))
    const mobileMenu = document.getElementById('mobile-menu')!
    await user.click(mobileMenu.querySelector('a[href="/favorites"]')!)
    expect(document.getElementById('mobile-menu')).toBeNull()
  })
})
