import { useState } from 'react'
import { Link, NavLink, Outlet, useNavigate } from 'react-router-dom'
import { api, errorText } from '../../api/client'
import { useApi } from '../../api/useApi'
import { useStore } from '../../app/store'
import { Content, Empty, ErrorNote } from '../../components/ui'
import { ProductGrid } from '../../components/ProductCard'

export const emptyAddress = { recipient: '', line1: '', line2: '', city: '', region: '', postal_code: '', country: 'US' }

const addressFields = [
  ['recipient', 'Recipient name', 'shipping name', 120], ['line1', 'Street address', 'shipping address-line1', 180],
  ['line2', 'Apartment, suite, etc. (optional)', 'shipping address-line2', 180],
  ['city', 'City', 'shipping address-level2', 100], ['region', 'State / region', 'shipping address-level1', 100],
  ['postal_code', 'Postal code', 'shipping postal-code', 24], ['country', 'Country code', 'shipping country', 2],
]

export function AddressFields({ value, onChange }) {
  return <div className="address-fields">
    {addressFields.map(([key, title, autocomplete, length]) =>
      <label key={key} className={['recipient', 'line1', 'line2'].includes(key) ? 'full' : ''}>{title}
        <input value={value[key]} onChange={event => onChange({ ...value, [key]: event.target.value })}
          maxLength={length} required={key !== 'line2'} autoComplete={autocomplete}
          pattern={key === 'country' ? '[A-Za-z]{2}' : undefined} placeholder={key === 'country' ? 'US' : undefined} />
      </label>)}
  </div>
}

export function AddressText({ address }) {
  return <address><strong>{address.recipient}</strong><br />{address.line1}{address.line2 && <><br />{address.line2}</>}<br />{address.city}, {address.region} {address.postal_code}<br />{address.country}</address>
}

export function AccountLayout() {
  const { signOut } = useStore()
  const navigate = useNavigate()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function logout() {
    setBusy(true)
    try { await signOut(); navigate('/') } catch (error) { setError(errorText(error)); setBusy(false) }
  }
  return <div className="shell page account-page">
    <h1>My account</h1>
    <div className="account-grid">
      <nav className="account-nav panel" aria-label="Account">
        <NavLink to="/account/profile">Profile</NavLink><NavLink to="/account/addresses">Addresses</NavLink><NavLink to="/account/orders">Orders</NavLink><NavLink to="/wishlist">Wishlist</NavLink><button className="text-button" disabled={busy} onClick={logout}>Sign out</button>
        <ErrorNote>{error}</ErrorNote>
      </nav>
      <div className="account-main"><Outlet /></div>
    </div>
  </div>
}

export function Profile() {
  const { user, updateUser, notify } = useStore()
  const request = useApi('/users/me')
  const [name, setName] = useState(user.name)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function submit(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try { const { data } = await api.patch('/users/me', { name }); updateUser(data); notify('Profile updated.') }
    catch (error) { setError(errorText(error)) }
    finally { setBusy(false) }
  }
  return <Content request={request}>{data => <form className="panel stack" onSubmit={submit}>
    <h2>Profile</h2><label>Name<input value={name} onChange={event => setName(event.target.value)} maxLength={120} required /></label>
    <label>Email<input readOnly value={data.email} /></label><ErrorNote>{error}</ErrorNote>
    <div><button className="button primary" disabled={busy}>Save profile</button></div>
  </form>}</Content>
}

function AddressEditor({ initial, onDone }) {
  const [value, setValue] = useState(() => Object.fromEntries(Object.keys(emptyAddress).map(key => [key, initial?.[key] ?? emptyAddress[key]])))
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function submit(event) {
    event.preventDefault()
    setBusy(true); setError('')
    try {
      if (initial) await api.patch('/users/me/addresses/' + initial.id, value)
      else await api.post('/users/me/addresses', value)
      onDone(true)
    } catch (error) { setError(errorText(error)) }
    finally { setBusy(false) }
  }
  return <form className="panel stack" onSubmit={submit}><h3>{initial ? 'Edit address' : 'Add address'}</h3>
    <AddressFields value={value} onChange={setValue} /><ErrorNote>{error}</ErrorNote>
    <div className="actions"><button className="button primary" disabled={busy}>Save address</button><button type="button" className="button outline" onClick={() => onDone(false)}>Cancel</button></div>
  </form>
}

export function Addresses() {
  const request = useApi('/users/me/addresses')
  const [editing, setEditing] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function remove(id) {
    if (!window.confirm('Delete this saved address?')) return
    setBusy(true); setError('')
    try { await api.delete('/users/me/addresses/' + id); request.reload() }
    catch (error) { setError(errorText(error)) }
    finally { setBusy(false) }
  }
  return <div className="stack">
    <div className="split"><h2>Saved addresses</h2><button className="button outline" onClick={() => setEditing('new')}>Add address</button></div>
    <ErrorNote>{error}</ErrorNote>
    {editing && <AddressEditor key={editing.id || 'new'} initial={editing === 'new' ? null : editing} onDone={saved => { setEditing(null); if (saved) request.reload() }} />}
    <Content request={request}>{items => items.length ? <div className="two-cards">{items.map(address => <div className="panel stack" key={address.id}>
      <AddressText address={address} /><div className="actions"><button className="text-button" onClick={() => setEditing(address)}>Edit</button><button className="text-button subtle-danger" disabled={busy} onClick={() => remove(address.id)}>Delete</button></div>
    </div>)}</div> : <Empty title="No saved addresses">Add a shipping address for faster checkout.</Empty>}</Content>
  </div>
}

export function Wishlist() {
  const { wishlist } = useStore()
  const request = useApi('/wishlist')
  const shown = request.data?.filter(product => wishlist.some(item => item.id === product.id)) || []
  return <div className="shell page wishlist"><div className="breadcrumbs"><Link to="/">Home</Link><span>/</span><span>Wishlist</span></div><h1>Wishlist</h1>
    <Content request={request}>{() => shown.length ? <ProductGrid products={shown} /> : <Empty title="Your wishlist is empty" link="/shop" action="Browse the shop">Save the gear you want to come back to.</Empty>}</Content>
  </div>
}

