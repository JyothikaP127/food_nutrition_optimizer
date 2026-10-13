import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { json, mockApi } from '../test/mockApi'
import { renderRoutes } from '../test/render'
import AccountPage from './AccountPage'
import RegisterPage from './RegisterPage'
import SignInPage from './SignInPage'

const ME = { email: 'cook@example.org', csrf_token: 'csrf-123' }
const routes = [
  { path: '/sign-in', element: <SignInPage /> },
  { path: '/register', element: <RegisterPage /> },
  { path: '/account', element: <AccountPage /> },
  { path: '/', element: <h1>Home page</h1> },
  { path: '/favorites', element: <h1>Favorites page</h1> },
]

// Nothing about the session may ever be written to web storage.
let storageWrites: ReturnType<typeof vi.spyOn>
beforeEach(() => {
  storageWrites = vi.spyOn(Storage.prototype, 'setItem')
})
afterEach(() => {
  expect(storageWrites).not.toHaveBeenCalled()
})

describe('Sign in', () => {
  it('signs in, sends credentials same-origin and goes to the requested page', async () => {
    const api = mockApi({
      '/api/auth/me': () => json({ detail: 'Please sign in to continue.' }, 401),
      '/api/auth/login': () => ME,
    })
    const user = userEvent.setup()
    renderRoutes(routes, '/sign-in?next=%2Ffavorites')
    await user.type(await screen.findByLabelText('Email'), 'Cook@Example.org')
    await user.type(screen.getByLabelText('Password'), 'correct horse battery')
    await user.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByRole('heading', { name: 'Favorites page' })).toBeInTheDocument()
    const login = api.requests.find((r) => r.url.pathname === '/api/auth/login')!
    expect(login.method).toBe('POST')
    expect(login.credentials).toBe('same-origin')
    expect(login.body).toEqual({ email: 'Cook@Example.org', password: 'correct horse battery' })
  })

  it('shows the generic failure message and stays on the form', async () => {
    mockApi({
      '/api/auth/me': () => json({ detail: 'x' }, 401),
      '/api/auth/login': () => json({ detail: 'Email or password is incorrect.' }, 401),
    })
    const user = userEvent.setup()
    renderRoutes(routes, '/sign-in')
    await user.type(await screen.findByLabelText('Email'), 'cook@example.org')
    await user.type(screen.getByLabelText('Password'), 'wrong password!!')
    await user.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Email or password is incorrect.')
    expect(screen.getByRole('heading', { level: 1, name: 'Sign in' })).toBeInTheDocument()
  })

  it('never redirects to another site after signing in', async () => {
    mockApi({ '/api/auth/me': () => json({ detail: 'x' }, 401), '/api/auth/login': () => ME })
    const user = userEvent.setup()
    renderRoutes(routes, '/sign-in?next=%2F%2Fevil.example')
    await user.type(await screen.findByLabelText('Email'), 'cook@example.org')
    await user.type(screen.getByLabelText('Password'), 'correct horse battery')
    await user.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByRole('heading', { name: 'Home page' })).toBeInTheDocument()
  })
})

describe('Register', () => {
  it('checks the passwords locally, then shows the server notice on the sign-in page', async () => {
    const api = mockApi({
      '/api/auth/me': () => json({ detail: 'x' }, 401),
      '/api/auth/register': () => json({ detail: 'If this email address can be used, your account is ready. Please sign in.' }, 202),
    })
    const user = userEvent.setup()
    renderRoutes(routes, '/register')
    await user.type(await screen.findByLabelText('Email'), 'new@example.org')
    await user.type(screen.getByLabelText('Password'), 'a long passphrase')
    await user.type(screen.getByLabelText('Repeat password'), 'a different one!')
    expect(screen.getByText('The passwords do not match.')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Create account' }))
    expect(api.callsTo('/api/auth/register')).toHaveLength(0)
    await user.clear(screen.getByLabelText('Repeat password'))
    await user.type(screen.getByLabelText('Repeat password'), 'a long passphrase')
    await user.click(screen.getByRole('button', { name: 'Create account' }))
    expect(await screen.findByRole('heading', { level: 1, name: 'Sign in' })).toBeInTheDocument()
    expect(screen.getByRole('status')).toHaveTextContent('your account is ready')
  })

  it('shows server validation messages', async () => {
    mockApi({
      '/api/auth/me': () => json({ detail: 'x' }, 401),
      '/api/auth/register': () => json({ detail: 'Enter a valid email address.' }, 422),
    })
    const user = userEvent.setup()
    renderRoutes(routes, '/register')
    await user.type(await screen.findByLabelText('Email'), 'nope')
    await user.type(screen.getByLabelText('Password'), 'a long passphrase')
    await user.type(screen.getByLabelText('Repeat password'), 'a long passphrase')
    await user.click(screen.getByRole('button', { name: 'Create account' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Enter a valid email address.')
  })
})

describe('Account', () => {
  it('asks signed-out visitors to sign in', async () => {
    mockApi({ '/api/auth/me': () => json({ detail: 'x' }, 401) })
    renderRoutes(routes, '/account')
    expect(await screen.findByRole('heading', { name: "You're not signed in" })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Sign in' })).toHaveAttribute('href', '/sign-in?next=%2Faccount')
  })

  it('shows who is signed in and signs out with the CSRF token', async () => {
    const api = mockApi({ '/api/auth/me': () => ME, '/api/auth/logout': () => new Response(null, { status: 204 }) })
    const user = userEvent.setup()
    renderRoutes(routes, '/account')
    expect(await screen.findByText('cook@example.org')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Sign out' }))
    expect(await screen.findByRole('heading', { name: 'Home page' })).toBeInTheDocument()
    const logout = api.requests.find((r) => r.url.pathname === '/api/auth/logout')!
    expect(logout.method).toBe('POST')
    expect(logout.headers.get('X-CSRF-Token')).toBe('csrf-123')
  })

  it('deletes the account only after password confirmation and reports a wrong password', async () => {
    let attempts = 0
    const api = mockApi({
      '/api/auth/me': () => ME,
      '/api/auth/delete-account': () =>
        ++attempts === 1 ? json({ detail: 'The password is incorrect.' }, 403) : new Response(null, { status: 204 }),
    })
    const user = userEvent.setup()
    renderRoutes(routes, '/account')
    await user.click(await screen.findByRole('button', { name: /Delete my account/ }))
    await user.type(screen.getByLabelText('Confirm with your password'), 'wrong one')
    await user.click(screen.getByRole('button', { name: 'Permanently delete' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('The password is incorrect.')
    await user.clear(screen.getByLabelText('Confirm with your password'))
    await user.type(screen.getByLabelText('Confirm with your password'), 'correct horse battery')
    await user.click(screen.getByRole('button', { name: 'Permanently delete' }))
    expect(await screen.findByRole('heading', { name: 'Home page' })).toBeInTheDocument()
    const calls = api.requests.filter((r) => r.url.pathname === '/api/auth/delete-account')
    expect(calls).toHaveLength(2)
    expect(calls[1].headers.get('X-CSRF-Token')).toBe('csrf-123')
    expect(calls[1].body).toEqual({ password: 'correct horse battery' })
  })
})

describe('Signed-out visitors', () => {
  it('can still browse public pages (the session check failing is not an error)', async () => {
    mockApi({ '/api/auth/me': () => json({ detail: 'x' }, 503) })
    renderRoutes(routes, '/')
    await waitFor(() => expect(screen.getByRole('heading', { name: 'Home page' })).toBeInTheDocument())
  })
})
