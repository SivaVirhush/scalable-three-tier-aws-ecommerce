import { useRef, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { api, errorText } from '../../api/client'
import { useApi } from '../../api/useApi'
import { useStore } from '../../app/store'
import { Content, Empty, ErrorNote, Loading, money } from '../../components/ui'
import { AddressFields, AddressText, emptyAddress } from '../account/Account'
import { Totals } from '../cart/Cart'

function CheckoutForm({ addresses, methods }) {
  const { cart, clearCart } = useStore()
  const navigate = useNavigate()
  const location = useLocation()
  const [selected, setSelected] = useState(addresses[0]?.id?.toString() || 'new')
  const [address, setAddress] = useState(emptyAddress)
  const [method, setMethod] = useState(methods[0]?.id || '')
  const [code, setCode] = useState(location.state?.coupon || '')
  const [quote, setQuote] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const keyRef = useRef(null)
  const values = { ...(selected === 'new' ? { shipping_address: address } : { address_id: Number(selected) }), payment_method: method, coupon: code.trim() || null }
  const signature = JSON.stringify([values, cart.items.map(item => [item.variant_id, item.quantity])])
  const currentQuote = quote?.signature === signature ? quote : null

  async function submit(event) {
    event.preventDefault()
    setBusy(true); setError('')
    try {
      if (!currentQuote) {
        const { data } = await api.post('/orders/preview', values)
        setQuote({ data, signature })
      } else {
        if (keyRef.current?.signature !== signature) {
          const storageKey = 'form-field-checkout:' + cart.items.map(item => item.variant_id + '-' + item.quantity).join('_')
          const existing = sessionStorage.getItem(storageKey)
          const key = existing || crypto.randomUUID()
          sessionStorage.setItem(storageKey, key)
          keyRef.current = { signature, key, storageKey }
        }
        const { data } = await api.post('/orders', { ...values, quoted_total: currentQuote.data.total }, { headers: { 'Idempotency-Key': keyRef.current.key } })
        sessionStorage.removeItem(keyRef.current.storageKey)
        clearCart()
        navigate('/orders/' + data.id + '/confirmation', { replace: true })
      }
    } catch (error) {
      setError(errorText(error))
      if (error.response?.status === 409) setQuote(null)
    }
    finally { setBusy(false) }
  }

  return <form className="shopping-grid" onSubmit={submit}>
    <div className="stack">
      <section className="panel stack"><h2>Shipping address</h2>
        {addresses.length > 0 && <label>Address<select value={selected} onChange={event => setSelected(event.target.value)}>{addresses.map(row => <option key={row.id} value={row.id}>{row.recipient} · {row.line1}</option>)}<option value="new">Enter a new address</option></select></label>}
        {selected === 'new' ? <AddressFields value={address} onChange={setAddress} /> : <AddressText address={addresses.find(row => String(row.id) === selected)} />}
      </section>
      <section className="panel stack"><h2>Payment</h2><label>Payment method<select value={method} required onChange={event => setMethod(event.target.value)}>{methods.map(item => <option key={item.id} value={item.id}>{item.label}</option>)}</select></label><p className="muted">Payment is due when your order arrives.</p></section>
    </div>
    <div className="panel stack summary-panel">
      <h2>Order summary</h2>
      <ul className="summary-items">{cart.items.map(item => <li key={item.id}><span>{item.quantity} × {item.name}</span><span>{money(item.price * item.quantity, cart.currency)}</span></li>)}</ul>
      <label>Coupon code (optional)<input value={code} onChange={event => setCode(event.target.value)} maxLength={40} /></label>
      <Totals value={currentQuote?.data || cart} checkout={Boolean(currentQuote)} />
      <ErrorNote>{error}</ErrorNote>
      <button className="button primary" disabled={busy || !methods.length}>{busy ? 'Please wait…' : currentQuote ? 'Place order' : 'Review total'}</button>
      <Link className="text-link" to="/cart">Back to bag</Link>
    </div>
  </form>
}

export function Checkout() {
  const { cart, cartLoading, cartError, retryCart } = useStore()
  const addresses = useApi('/users/me/addresses')
  const methods = useApi('/payments/methods')
  return <div className="shell page">
    <h1>Checkout</h1>
    {cartLoading ? <Loading text="Loading your bag…" /> : cartError ? <ErrorNote retry={retryCart}>{cartError}</ErrorNote>
      : !cart.items.length ? <Empty title="Your bag is empty" link="/shop" action="Browse the shop" />
      : <Content request={addresses}>{rows => <Content request={methods}>{options => <CheckoutForm addresses={rows} methods={options} />}</Content>}</Content>}
  </div>
}


