import { AlertCircle, ChevronLeft, ChevronRight, Loader, PackageSearch } from 'lucide-react'
import { Link, Navigate, useLocation } from 'react-router-dom'
import { useStore } from '../app/store'

export function money(amount, currency = 'USD') {
  return new Intl.NumberFormat('en', { style: 'currency', currency }).format((amount || 0) / 100)
}

export function dateLabel(date) {
  return new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' }).format(new Date(date))
}

export function label(value) {
  return String(value || '').replaceAll('_', ' ').replace(/^./, char => char.toUpperCase())
}

export function ErrorNote({ children, retry }) {
  if (!children) return null
  return <div className="error-note" role="alert"><AlertCircle size={17} /><span>{children}</span>{retry && <button className="text-button" onClick={retry}>Retry</button>}</div>
}

export function Loading({ text = 'Loading…' }) {
  return <div className="loading" role="status"><Loader size={19} /> {text}</div>
}

export function Empty({ title, children, link, action }) {
  return <div className="empty-state"><PackageSearch size={32} strokeWidth={1.35} /><h2>{title}</h2>
    {children && <p>{children}</p>}{link && <Link className="button primary" to={link}>{action}</Link>}</div>
}

export function Content({ request, children }) {
  if (request.loading) return <Loading />
  if (request.error) return <ErrorNote retry={request.reload}>{request.error}</ErrorNote>
  return request.data != null ? children(request.data) : null
}

export function Pager({ page, total, limit, onChange }) {
  const count = Math.max(1, Math.ceil(total / limit))
  if (page === 1 && count === 1) return null
  return <nav className="pager" aria-label="Pagination">
    <button className="button outline compact" disabled={page <= 1} onClick={() => onChange(page - 1)}><ChevronLeft size={17} /> Previous</button>
    <span>Page {page} of {count}</span>
    <button className="button outline compact" disabled={page >= count} onClick={() => onChange(page + 1)}>Next <ChevronRight size={17} /></button>
  </nav>
}

export function Picture({ src, alt = '', eager = false, className = '' }) {
  return src ? <img className={className} src={src} alt={alt} loading={eager ? 'eager' : 'lazy'}
    onError={event => { event.currentTarget.style.visibility = 'hidden' }}
    onLoad={event => { event.currentTarget.style.visibility = 'visible' }} /> : null
}

export function RequireRole({ role = 'customer', children }) {
  const { user, authLoading } = useStore()
  const location = useLocation()
  if (authLoading) return <Loading text="Checking your session…" />
  if (user?.role === role) return children
  const login = role === 'admin' ? '/admin/login' : '/login'
  return <Navigate to={login} replace state={{ from: location.pathname + location.search }} />
}

export function Badge({ value }) {
  return <span className={'status status-' + value}>{label(value)}</span>
}

