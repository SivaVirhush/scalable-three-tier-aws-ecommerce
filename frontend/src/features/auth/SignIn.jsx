import { useState } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom'
import { errorText } from '../../api/client'
import { useStore } from '../../app/store'
import { ErrorNote, Loading } from '../../components/ui'
import { Wordmark } from '../../layouts/StoreLayout'

export function SignIn({ register = false, admin = false }) {
  const { authLoading, user, signIn } = useStore()
  const location = useLocation()
  const navigate = useNavigate()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const initial = admin ? '/admin' : '/account/profile'
  const from = location.state?.from
  const next = typeof from === 'string' && from.startsWith('/') && !from.startsWith('//') && (admin === from.startsWith('/admin')) ? from : initial

  async function submit(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    const values = Object.fromEntries(new FormData(event.currentTarget))
    try {
      await signIn(register ? 'register' : 'login', values, admin)
      navigate(next, { replace: true })
    } catch (error) { setError(error.response ? errorText(error) : error.message) }
    finally { setBusy(false) }
  }

  if (authLoading) return <Loading text="Checking your session…" />
  if (user?.role === (admin ? 'admin' : 'customer')) return <Navigate to={next} replace />
  return <div className={'auth-page ' + (admin ? 'admin-auth' : '')}>
    {admin && <Wordmark />}
    <form className="panel auth-panel" onSubmit={submit}>
      <h1>{admin ? 'Admin sign in' : register ? 'Create an account' : 'Sign in'}</h1>
      <p>{admin ? 'Access store management.' : register ? 'Save your bag, addresses, and order history.' : 'Welcome back to Form & Field.'}</p>
      {register && <label>Name<input name="name" required maxLength={120} autoComplete="name" /></label>}
      <label>Email<input type="email" name="email" required maxLength={254} autoComplete="email" /></label>
      <label>Password<input type="password" name="password" required minLength={register ? 12 : undefined} maxLength={128} autoComplete={register ? 'new-password' : 'current-password'} />{register && <small>Use at least 12 characters.</small>}</label>
      <ErrorNote>{error}</ErrorNote>
      <button className="button primary" disabled={busy}>{busy ? 'Please wait…' : register ? 'Create account' : 'Sign in'}</button>
      {admin ? <Link className="text-link" to="/">Back to the store</Link> : <p>{register ? 'Already have an account?' : 'New to Form & Field?'} <Link className="text-link" to={register ? '/login' : '/register'} state={location.state}>{register ? 'Sign in' : 'Create an account'}</Link></p>}
    </form>
  </div>
}

