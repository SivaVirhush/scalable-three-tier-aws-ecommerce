import { useState } from 'react'
import { Minus, Plus, Trash2 } from 'lucide-react'
import { Link } from 'react-router-dom'
import { api, errorText } from '../../api/client'
import { useStore } from '../../app/store'
import { Empty, ErrorNote, Loading, money, Picture } from '../../components/ui'

export function Totals({ value, checkout = false, couponDiscount = 0 }) {
  const currency = value.currency
  const discount = value.coupon_discount ?? couponDiscount
  return <dl className="totals">
    <div><dt>Subtotal</dt><dd>{money(value.subtotal, currency)}</dd></div>
    {value.item_discount > 0 && <div><dt>Product discounts</dt><dd>−{money(value.item_discount, currency)}</dd></div>}
    {discount > 0 && <div><dt>Coupon discount</dt><dd>−{money(discount, currency)}</dd></div>}
    {checkout && <div><dt>Shipping</dt><dd>{value.shipping ? money(value.shipping, currency) : 'Free'}</dd></div>}
    <div className="total-line"><dt>{checkout ? 'Total' : 'Estimated total'}</dt><dd>{money(value.total - (value.coupon_discount == null ? couponDiscount : 0), currency)}</dd></div>
  </dl>
}

export function Cart() {
  const { user, authLoading, cartLoading, cartError, retryCart, cart, setQuantity } = useStore()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(null)
  const [code, setCode] = useState('')
  const [coupon, setCoupon] = useState(null)
  async function change(id, quantity) {
    setBusy(id); setError('')
    try { await setQuantity(id, quantity); setCoupon(null) }
    catch (error) { setError(errorText(error)) }
    finally { setBusy(null) }
  }
  async function apply(event) {
    event.preventDefault(); setBusy('coupon'); setError(''); setCoupon(null)
    try { const { data } = await api.post('/coupons/validate', { code }); setCoupon(data); setCode(data.code) }
    catch (error) { setError(errorText(error)) }
    finally { setBusy(null) }
  }
  const unavailable = cart.items.some(item => !item.available)
  return <div className="shell page">
    <h1>Shopping bag</h1>
    {authLoading || cartLoading ? <Loading text="Loading your bag…" /> : cartError ? <ErrorNote retry={retryCart}>{cartError}</ErrorNote>
      : !cart.items.length ? <Empty title="Your bag is empty" link="/shop" action="Browse the shop">Add something for your next adventure.</Empty>
      : <div className="shopping-grid">
        <div className="panel cart-lines">
          {cart.items.map(item => <article key={item.id} className="cart-line">
            <Link className="cart-image" to={'/products/' + item.slug}><Picture src={item.image} alt={item.name} /></Link>
            <div><Link className="product-title" to={'/products/' + item.slug}>{item.name}</Link><p>{item.label}</p><p>{money(item.price, cart.currency)} each</p>{!item.available && <p className="subtle-danger">Quantity unavailable. Update or remove this item.</p>}</div>
            <div className="cart-controls"><div className="stepper" aria-label={'Quantity for ' + item.name}>
              <button aria-label={'Decrease quantity of ' + item.name} disabled={busy !== null || item.quantity <= 1} onClick={() => change(item.id, Math.min(item.quantity - 1, Math.max(1, item.stock)))}><Minus size={15} /></button>
              <span>{item.quantity}</span><button aria-label={'Increase quantity of ' + item.name} disabled={busy !== null || item.quantity >= Math.min(item.stock, 99)} onClick={() => change(item.id, item.quantity + 1)}><Plus size={15} /></button>
            </div><button className="icon-button remove-line" aria-label={'Remove ' + item.name} disabled={busy !== null} onClick={() => change(item.id, 0)}><Trash2 size={17} /></button></div>
          </article>)}
        </div>
        <div className="panel stack summary-panel">
          <h2>Bag summary</h2>
          <Totals value={cart} couponDiscount={coupon?.discount} />
          {user?.role === 'customer' && <form className="coupon-form" onSubmit={apply}><label>Coupon code<input value={code} onChange={event => { setCode(event.target.value); setCoupon(null) }} required maxLength={40} /></label><button className="button outline compact" disabled={busy !== null}>Apply</button></form>}
          {coupon && <p className="stock-in">{coupon.code} applied.</p>}
          <ErrorNote>{error}</ErrorNote>
          {unavailable ? <p className="muted">Resolve stock issues to continue.</p> : <Link className="button primary" to="/checkout" state={{ coupon: coupon?.code }}>Continue to checkout</Link>}
          <Link className="text-link" to="/shop">Continue shopping</Link>
        </div>
      </div>}
  </div>
}
