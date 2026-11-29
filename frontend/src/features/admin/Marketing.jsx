import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { useApi } from '../../api/useApi'
import { Badge, Content, dateLabel, ErrorNote, label } from '../../components/ui'
import { Heading, major, minor, optionalNumber, PagedTable, useMutation } from './tools'

const states = ['pending', 'published', 'rejected']

function ModerateReview({ row, onSave }) {
  const [status, setStatus] = useState(row.status)
  const mutation = useMutation()
  return <article className="panel stack">
    <div className="split"><strong>{row.author} · {row.rating}/5</strong><Badge value={row.status} /></div>
    <p className="muted">Product #{row.product_id} · {dateLabel(row.created_at)}</p><p>{row.body}</p>
    <form className="admin-filters" onSubmit={event => { event.preventDefault(); mutation.run(api => api.patch('/admin/reviews/' + row.id + '/moderation', { status }), onSave, 'Review updated.') }}>
      <label>Moderation status<select value={status} onChange={event => setStatus(event.target.value)}>{states.map(option => <option key={option} value={option}>{label(option)}</option>)}</select></label>
      <button className="button outline" disabled={mutation.busy || status === row.status}>Update review</button>
    </form><ErrorNote>{mutation.error}</ErrorNote>
  </article>
}

export function AdminReviews() {
  const [status, setStatus] = useState('')
  const path = '/admin/reviews' + (status ? '?status=' + status : '')
  return <div className="stack"><Heading title="Reviews" /><label className="filter-control">Status<select value={status} onChange={event => setStatus(event.target.value)}><option value="">All statuses</option>{states.map(value => <option key={value} value={value}>{label(value)}</option>)}</select></label>
    <PagedTable key={path} path={path} empty="No reviews found" action={(rows, reload) => <div className="two-cards">{rows.map(row => <ModerateReview key={row.id} row={row} onSave={reload} />)}</div>} />
  </div>
}

const couponColumns = [
  ['Code', row => <Link className="text-link" to={'/admin/coupons/' + row.id}>{row.code}</Link>],
  ['Discount', row => row.kind === 'percent' ? row.amount + '%' : major(row.amount) + ' fixed'],
  ['Limit', row => row.max_uses ?? 'Unlimited'], ['Status', row => <Badge value={row.active ? 'active' : 'archived'} />],
]

export function AdminCoupons() {
  return <div className="stack"><Heading title="Coupons" add="/admin/coupons/new" addLabel="Add coupon" />
    <PagedTable path="/admin/coupons" columns={couponColumns} empty="No coupons yet" />
  </div>
}

function localDatetime(value) {
  if (!value) return ''
  const date = new Date(value)
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16)
}

function CouponForm({ coupon, onSave }) {
  const [kind, setKind] = useState(coupon?.kind || 'percent')
  const navigate = useNavigate()
  const mutation = useMutation()
  const path = '/admin/coupons' + (coupon ? '/' + coupon.id : '')
  function submit(event) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    const datetime = key => data.get(key) ? new Date(data.get(key)).toISOString() : null
    const values = {
      code: data.get('code'), kind, amount: kind === 'percent' ? Number(data.get('amount')) : minor(data.get('amount')),
      minimum: minor(data.get('minimum')), starts_at: datetime('starts_at'), ends_at: datetime('ends_at'),
      max_uses: optionalNumber(data.get('max_uses')), per_customer: optionalNumber(data.get('per_customer')), active: data.has('active'),
    }
    mutation.run(api => coupon ? api.patch(path, values) : api.post(path, values), result => {
      if (coupon) onSave()
      else navigate('/admin/coupons/' + result.id, { replace: true })
    }, 'Coupon saved.')
  }
  function archive() {
    if (window.confirm('Archive this coupon?'))
      mutation.run(api => api.delete(path), onSave, 'Coupon archived.')
  }
  return <form className="panel stack" onSubmit={submit}>
    <div className="admin-form-grid">
      <label>Code<input name="code" defaultValue={coupon?.code} required maxLength={40} /></label>
      <label>Type<select name="kind" value={kind} onChange={event => setKind(event.target.value)}><option value="percent">Percent</option><option value="fixed">Fixed amount</option></select></label>
      <label>{kind === 'percent' ? 'Percentage' : 'Discount amount'}<input key={kind} name="amount" type="number" min={kind === 'percent' ? '1' : '0.01'} max={kind === 'percent' ? '100' : '100000'} step={kind === 'percent' ? '1' : '0.01'} defaultValue={kind === coupon?.kind ? (kind === 'percent' ? coupon.amount : major(coupon.amount)) : ''} required /></label>
      <label>Minimum spend<input name="minimum" type="number" min="0" max="100000" step="0.01" defaultValue={major(coupon?.minimum ?? 0)} required /></label>
      <label>Available from (local time)<input name="starts_at" type="datetime-local" defaultValue={localDatetime(coupon?.starts_at)} /></label>
      <label>Available until (local time)<input name="ends_at" type="datetime-local" defaultValue={localDatetime(coupon?.ends_at)} /></label>
      <label>Total usage limit<input name="max_uses" type="number" min="1" max="1000000" defaultValue={coupon?.max_uses ?? ''} placeholder="Unlimited" /></label>
      <label>Per customer limit<input name="per_customer" type="number" min="1" max="1000000" defaultValue={coupon?.per_customer ?? ''} placeholder="Unlimited" /></label>
    </div>
    <label className="check-field"><input type="checkbox" name="active" defaultChecked={coupon?.active ?? true} /> Active</label>
    <ErrorNote>{mutation.error}</ErrorNote><div className="actions"><button className="button primary" disabled={mutation.busy}>{coupon ? 'Save coupon' : 'Create coupon'}</button>{coupon?.active && <button type="button" className="button outline" disabled={mutation.busy} onClick={archive}>Archive coupon</button>}</div>
  </form>
}

export function AdminCoupon({ create = false }) {
  const { id } = useParams()
  const request = useApi(create ? null : '/admin/coupons/' + encodeURIComponent(id))
  const form = row => <><Heading title={row?.code || 'Add coupon'} back="/admin/coupons" /><CouponForm coupon={row} onSave={request.reload} /></>
  return <div className="stack">{create ? form(null) : <Content request={request}>{form}</Content>}</div>
}

