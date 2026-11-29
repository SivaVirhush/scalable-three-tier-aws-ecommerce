import { useState } from 'react'
import { CheckCircle2 } from 'lucide-react'
import { Link, useParams } from 'react-router-dom'
import { useApi } from '../../api/useApi'
import { Badge, Content, dateLabel, Empty, money, Pager, Picture } from '../../components/ui'
import { AddressText } from '../account/Account'
import { Totals } from '../cart/Cart'

export function OrderTable({ items, admin = false }) {
  return <div className="table-wrap"><table><thead><tr><th>Order</th><th>Date</th><th>Status</th><th>Total</th></tr></thead><tbody>
    {items.map(order => <tr key={order.id}><td><Link className="text-link" to={(admin ? '/admin/orders/' : '/account/orders/') + order.id}>#{order.id}</Link></td><td>{dateLabel(order.created_at)}</td><td><Badge value={order.status} /></td><td>{money(order.total, order.currency)}</td></tr>)}
  </tbody></table></div>
}

export function OrderHistory() {
  const [page, setPage] = useState(1)
  const request = useApi('/orders?page=' + page)
  return <div className="stack"><h2>Order history</h2>
    <Content request={request}>{data => data.total ? <><OrderTable items={data.items} /><Pager page={page} total={data.total} limit={data.limit} onChange={setPage} /></> : <Empty title="No orders yet" link="/shop" action="Browse the shop" />}</Content>
  </div>
}

export function OrderContent({ order }) {
  return <div className="stack">
    <div className="split"><h2>Order #{order.id}</h2><Badge value={order.status} /></div>
    <div className="two-cards">
      <section className="panel stack"><h3>Shipping address</h3><AddressText address={order.shipping_address} /></section>
      <section className="panel stack"><h3>Payment</h3>{order.payments.map(payment => <div className="split" key={payment.id}><span>Pay on delivery</span><Badge value={payment.status} /></div>)}</section>
    </div>
    <section className="panel stack"><h3>Items</h3>
      {order.items.map(item => <div className="order-line" key={item.id}><div className="cart-image"><Picture src={item.image} alt={item.name} /></div><div><strong>{item.name}</strong><p className="muted">{item.variant_label} · Qty {item.quantity}</p></div><span>{money(item.quantity * item.unit_price, order.currency)}</span></div>)}
      <Totals value={order} checkout />
    </section>
    <section className="panel stack"><h3>Order status</h3><ol className="timeline">{order.history.map((event, index) => <li key={event.created_at + index}><Badge value={event.status} /><span>{dateLabel(event.created_at)}</span>{event.note && <p>{event.note}</p>}</li>)}</ol></section>
  </div>
}

export function OrderDetail({ confirmation = false }) {
  const { id } = useParams()
  const request = useApi('/orders/' + encodeURIComponent(id))
  const body = <Content request={request}>{order => <>
    {confirmation && <div className="confirmation panel"><CheckCircle2 size={36} /><h1>Order confirmed</h1><p>Your order is in. You can follow it from your account.</p><Link className="button primary" to={'/account/orders/' + order.id}>Track order</Link></div>}
    <OrderContent order={order} />
  </>}</Content>
  return confirmation ? <div className="shell page narrow stack">{body}</div> : <div className="stack"><Link className="text-link" to="/account/orders">Back to orders</Link>{body}</div>
}

