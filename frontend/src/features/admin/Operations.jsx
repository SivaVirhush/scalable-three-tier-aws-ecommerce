import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { useApi } from '../../api/useApi'
import { Badge, Content, dateLabel, Empty, ErrorNote, label, money, Pager } from '../../components/ui'
import { OrderContent, OrderTable } from '../orders/Orders'
import { DataTable, Heading, PagedTable, SearchBar, useMutation } from './tools'

export function AdminDashboard() {
  const request = useApi('/admin/dashboard')
  return <div className="stack"><Heading title="Store overview" />
    <Content request={request}>{data => <>
      <div className="metric-grid">
        {[
          ['Active products', data.active_products, '/admin/products'],
          ['Open orders', data.open_orders, '/admin/orders'],
          ['Active customers', data.active_customers, '/admin/customers'],
          ['Low-stock variants', data.low_stock_variants, '/admin/inventory'],
          ['Pending reviews', data.pending_reviews, '/admin/reviews'],
        ].map(([text, value, path]) => <Link className="panel metric" key={text} to={path}><span>{text}</span><strong>{value}</strong></Link>)}
      </div>
      <section className="stack"><div className="split"><h2>Recent orders</h2><Link className="text-link" to="/admin/orders">View orders</Link></div>
        {data.recent_orders.length ? <OrderTable items={data.recent_orders} admin /> : <Empty title="No orders yet">Orders will appear here as customers check out.</Empty>}
      </section>
    </>}</Content>
  </div>
}

function CategoryForm({ row, onSave }) {
  const mutation = useMutation()
  function submit(event) {
    event.preventDefault()
    const values = Object.fromEntries(new FormData(event.currentTarget))
    values.position = Number(values.position)
    mutation.run(api => api.patch('/admin/categories/' + row.id, values), onSave, 'Category saved.')
  }
  return <form className="panel stack" onSubmit={submit}>
    <h2>{row.name}</h2>
    <label>Description<textarea name="description" defaultValue={row.description} maxLength={1000} rows={3} /></label>
    <label>Image path or HTTPS URL<input name="image" defaultValue={row.image} maxLength={600} /></label>
    <label>Position<input name="position" type="number" min="0" max="1000" required defaultValue={row.position} /></label>
    <ErrorNote>{mutation.error}</ErrorNote><div><button className="button outline" disabled={mutation.busy}>Save category</button></div>
  </form>
}

export function AdminCategories() {
  const request = useApi('/admin/categories')
  return <div className="stack"><Heading title="Categories" /><Content request={request}>{items => items.length
    ? <div className="two-cards">{items.map(row => <CategoryForm row={row} key={row.id} onSave={request.reload} />)}</div>
    : <Empty title="No categories available" />}</Content></div>
}

const stockColumns = [
  ['Product', row => <Link className="text-link" to={'/admin/inventory/' + row.id}>{row.product_name}</Link>],
  ['SKU', row => row.sku], ['Variant', row => row.label], ['In stock', row => row.stock],
  ['Status', row => <Badge value={row.active ? 'active' : 'archived'} />],
]
const movementColumns = [
  ['Date', row => dateLabel(row.created_at)], ['Change', row => row.delta > 0 ? '+' + row.delta : row.delta],
  ['Reason', row => row.reason], ['Order', row => row.order_id ? <Link className="text-link" to={'/admin/orders/' + row.order_id}>#{row.order_id}</Link> : '—'],
]

export function AdminInventory() {
  const [low, setLow] = useState(false)
  return <div className="stack"><Heading title="Inventory" />
    <label className="check-field"><input type="checkbox" checked={low} onChange={event => setLow(event.target.checked)} /> Show low stock only</label>
    <PagedTable key={String(low)} path={'/admin/inventory?low_stock=' + low} columns={stockColumns} empty="No matching variants" />
  </div>
}

function StockForm({ info, onSave }) {
  const mutation = useMutation()
  function submit(event) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    mutation.run(api => api.post('/admin/inventory/' + info.id + '/adjustments', {
      delta: Number(form.get('delta')), reason: form.get('reason'),
    }), onSave, 'Inventory adjusted.')
  }
  return <form className="panel stack" onSubmit={submit}><div className="split"><h2>Stock adjustment</h2><strong>{info.stock} in stock</strong></div>
    <p className="muted">{info.sku} · {info.label}</p>
    <div className="admin-form-grid"><label>Quantity change<input type="number" required name="delta" min="-1000000" max="1000000" placeholder="e.g. −2 or 5" /></label><label>Reason<input name="reason" required minLength={3} maxLength={180} /></label></div>
    <ErrorNote>{mutation.error}</ErrorNote><div><button className="button primary" disabled={mutation.busy}>Apply adjustment</button></div>
  </form>
}

export function AdminStock() {
  const { id } = useParams()
  const path = '/admin/inventory/' + encodeURIComponent(id)
  const request = useApi(path)
  return <div className="stack"><Content request={request}>{row => <>
    <Heading title={row.product_name} back="/admin/inventory" /><StockForm info={row} onSave={request.reload} />
    <h2>Stock movements</h2><PagedTable path={path + '/movements'} columns={movementColumns} empty="No stock movements recorded" />
  </>}</Content></div>
}

const orderStates = ['confirmed', 'processing', 'shipped', 'delivered', 'cancelled']
const transitions = { confirmed: ['processing', 'cancelled'], processing: ['shipped', 'cancelled'], shipped: ['delivered'] }

export function AdminOrders() {
  const [status, setStatus] = useState('')
  const path = '/admin/orders' + (status ? '?status=' + status : '')
  return <div className="stack"><Heading title="Orders" /><label className="filter-control">Status<select value={status} onChange={event => setStatus(event.target.value)}><option value="">All statuses</option>{orderStates.map(row => <option key={row} value={row}>{label(row)}</option>)}</select></label>
    <PagedTable key={path} path={path} empty="No orders found" action={items => <OrderTable items={items} admin />} /></div>
}

function ManageOrder({ order, onSave }) {
  const mutation = useMutation()
  const options = transitions[order.status] || []
  const canCollect = order.status === 'delivered' && order.payments.some(row => row.status === 'pending')
  const path = '/admin/orders/' + order.id

  function update(event) {
    event.preventDefault()
    const values = Object.fromEntries(new FormData(event.currentTarget))
    if (values.status === 'cancelled' && !window.confirm('Cancel this order and return its items to stock?')) return
    mutation.run(api => api.patch(path + '/status', values), onSave, 'Order status updated.')
  }

  if (!options.length && !canCollect) return null
  return <div className="panel stack"><h2>Manage order</h2>
    {options.length > 0 && <form className="stack" onSubmit={update}><div className="admin-form-grid">
      <label>Next status<select name="status">{options.map(row => <option key={row} value={row}>{label(row)}</option>)}</select></label>
      <label>Status note (optional)<input name="note" maxLength={400} /></label>
    </div><div><button className="button primary" disabled={mutation.busy}>Update status</button></div></form>}
    {canCollect && <div><button className="button primary" disabled={mutation.busy} onClick={() => mutation.run(api => api.patch(path + '/payment-status', { status: 'paid' }), onSave, 'Payment recorded.')}>Record payment collected</button></div>}
    <ErrorNote>{mutation.error}</ErrorNote></div>
}

export function AdminOrder() {
  const { id } = useParams()
  const request = useApi('/admin/orders/' + encodeURIComponent(id))
  return <div className="stack"><Heading title="Order details" back="/admin/orders" />
    <Content request={request}>{order => <><ManageOrder order={order} onSave={request.reload} /><OrderContent order={order} /></>}</Content></div>
}

const customerColumns = [
  ['Name', row => <Link className="text-link" to={'/admin/customers/' + row.id}>{row.name}</Link>],
  ['Email', row => row.email], ['Joined', row => dateLabel(row.created_at)], ['Status', row => <Badge value={row.active ? 'active' : 'inactive'} />],
]

export function AdminCustomers() {
  const [search, setSearch] = useState('')
  const path = '/admin/customers?search=' + encodeURIComponent(search)
  return <div className="stack"><Heading title="Customers" />
    <SearchBar label="Search customers" onChange={setSearch} /><PagedTable key={path} path={path} columns={customerColumns} empty="No customers found" />
  </div>
}

export function AdminCustomer() {
  const { id } = useParams()
  const [page, setPage] = useState(1)
  const path = '/admin/customers/' + encodeURIComponent(id)
  const request = useApi(path + '?page=' + page)
  const mutation = useMutation()
  function change(row) {
    if (row.active && !window.confirm('Deactivate this customer and end their active sessions?')) return
    mutation.run(api => api.patch(path, { active: !row.active }), request.reload, 'Customer updated.')
  }
  return <div className="stack"><Heading title="Customer details" back="/admin/customers" /><Content request={request}>{row => <>
    <div className="panel stack"><div className="split"><h2>{row.name}</h2><Badge value={row.active ? 'active' : 'inactive'} /></div>
      <p>{row.email}</p><p className="muted">Joined {dateLabel(row.created_at)}</p><ErrorNote>{mutation.error}</ErrorNote>
      <div><button className="button outline" disabled={mutation.busy} onClick={() => change(row)}>{row.active ? 'Deactivate account' : 'Reactivate account'}</button></div>
    </div>
    <h2>Order history</h2>{row.orders.total ? <><OrderTable items={row.orders.items} admin /><Pager page={page} limit={row.orders.limit} total={row.orders.total} onChange={setPage} /></> : <Empty title="No orders from this customer" />}
  </>}</Content></div>
}

export function AdminSales() {
  const [range, setRange] = useState('')
  const request = useApi('/admin/sales' + range)
  const [start, setStart] = useState('')
  const [end, setEnd] = useState('')
  function submit(event) {
    event.preventDefault()
    const params = new URLSearchParams()
    if (start) params.set('start', start)
    if (end) params.set('end', end)
    setRange(params.size ? '?' + params : '')
  }

  return <div className="stack"><Heading title="Sales overview" />
    <form className="admin-filters" onSubmit={submit}><label>Start date<input type="date" value={start} max={end || undefined} onChange={event => setStart(event.target.value)} /></label><label>End date<input type="date" value={end} min={start || undefined} onChange={event => setEnd(event.target.value)} /></label><button className="button outline">Apply dates</button></form>
    <Content request={request}>{data => <>
      <p className="muted">{data.start} to {data.end} (UTC)</p>
      <div className="metric-grid">{[['Orders', data.orders], ['Order value', money(data.order_total, data.currency)], ['Payments collected', money(data.collected_total, data.currency)]].map(([text, value]) => <div className="panel metric" key={text}><span>{text}</span><strong>{value}</strong></div>)}</div>
      <h2>Daily sales</h2>
      <DataTable rows={data.days.map(row => ({ ...row, id: row.day })).reverse()} columns={[
        ['Day (UTC)', row => row.day], ['Orders', row => row.orders], ['Order value', row => money(row.order_total, data.currency)], ['Payments collected', row => money(row.collected_total, data.currency)],
      ]} />
    </>}</Content>
  </div>
}

