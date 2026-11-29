import { useEffect, useState } from 'react'
import { ShoppingBag, Star } from 'lucide-react'
import { Link, useLocation, useParams } from 'react-router-dom'
import { api, errorText } from '../../api/client'
import { useApi } from '../../api/useApi'
import { useStore } from '../../app/store'
import { WishlistButton } from '../../components/ProductCard'
import { Badge, Content, dateLabel, ErrorNote, label, money, Pager, Picture } from '../../components/ui'

function ReviewForm({ slug, own, reload }) {
  const [body, setBody] = useState(own?.body || '')
  const [rating, setRating] = useState(own?.rating || 5)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function submit(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      if (own) await api.patch('/reviews/' + own.id, { rating, body })
      else await api.post('/products/' + slug + '/reviews', { rating, body })
      reload()
    } catch (error) { setError(errorText(error)) }
    finally { setBusy(false) }
  }

  async function remove() {
    if (!window.confirm('Delete your review?')) return
    setBusy(true)
    setError('')
    try { await api.delete('/reviews/' + own.id); reload() }
    catch (error) { setError(errorText(error)) }
    finally { setBusy(false) }
  }

  return <form className="review-form panel" onSubmit={submit}>
    <h3>{own ? 'Your review' : 'Write a review'}</h3>
    {own && <div><Badge value={own.status} />{own.status === 'pending' && <p className="muted">Your review is awaiting moderation.</p>}</div>}
    <label>Rating<select value={rating} onChange={event => setRating(Number(event.target.value))}>{[5, 4, 3, 2, 1].map(value => <option key={value} value={value}>{value} {value === 1 ? 'star' : 'stars'}</option>)}</select></label>
    <label>Review<textarea rows={4} required minLength={5} maxLength={3000} value={body} onChange={event => setBody(event.target.value)} /></label>
    <ErrorNote>{error}</ErrorNote>
    <div className="actions"><button className="button primary" disabled={busy}>{own ? 'Save review' : 'Submit review'}</button>{own && <button type="button" className="button outline" disabled={busy} onClick={remove}>Delete review</button>}</div>
  </form>
}

function Reviews({ product, refreshProduct }) {
  const [page, setPage] = useState(1)
  const { user } = useStore()
  const location = useLocation()
  const root = '/products/' + product.slug + '/reviews'
  const reviews = useApi(root + '?page=' + page)
  const own = useApi(user?.role === 'customer' ? root + '/me' : null)
  function refresh() { own.reload(); reviews.reload(); refreshProduct() }
  return <section className="reviews-section" id="reviews">
    <h2>Customer reviews</h2>
    <p className="rating review-score"><Star size={19} fill="currentColor" />{product.review_count ? product.rating.toFixed(1) + ' · ' + product.review_count + ' reviews' : 'No ratings yet'}</p>
    <div className="review-grid">
      <div><Content request={reviews}>{data => <>
        {data.items.length ? data.items.map(review => <article key={review.id} className="review-entry"><div><strong>{review.author}</strong><span>{dateLabel(review.created_at)}</span></div><p className="rating">{'★'.repeat(review.rating)} <span className="sr-only">{review.rating} stars</span></p><p>{review.body}</p></article>) : <p className="muted">Be the first to review this product.</p>}
        <Pager page={page} total={data.total} limit={data.limit} onChange={setPage} />
      </>}</Content></div>
      <div>{user?.role === 'customer' ? own.loading ? <p>Loading your review…</p> : own.error ? <ErrorNote retry={own.reload}>{own.error}</ErrorNote>
        : <ReviewForm key={own.data?.updated_at || 'new'} own={own.data} slug={product.slug} reload={refresh} /> : <Link className="button outline" to="/login" state={{ from: location.pathname }}>Sign in to write a review</Link>}</div>
    </div>
  </section>
}

function Detail({ product, reload }) {
  const { addToCart, authLoading } = useStore()
  const [variantId, setVariantId] = useState(() => product.variants.find(row => row.stock > 0)?.id || product.variants[0]?.id)
  const [image, setImage] = useState(0)
  const [quantity, setQuantity] = useState(1)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const variant = product.variants.find(row => row.id === variantId)
  const asset = product.images[image] || product.images[0]
  useEffect(() => { setQuantity(1) }, [variantId])

  async function add(event) {
    event.preventDefault()
    if (!variant?.stock) return
    setBusy(true)
    setError('')
    try { await addToCart(product, variant, quantity) }
    catch (error) { setError(error.response ? errorText(error) : error.message) }
    finally { setBusy(false) }
  }

  return <>
    <div className="breadcrumbs"><Link to="/">Home</Link><span>/</span><Link to={'/shop/' + product.category.slug}>{product.category.name}</Link><span>/</span><span>{product.name}</span></div>
    <div className="detail-grid">
      <div>
        <div className="detail-media"><Picture key={asset?.path} src={asset?.path} alt={asset?.alt || product.name} eager /></div>
        {product.images.length > 1 && <div className="thumbnails">{product.images.map((asset, index) => <button key={asset.id} onClick={() => setImage(index)} aria-label={asset.alt || 'View image ' + (index + 1)} aria-pressed={image === index}><Picture src={asset.path} /></button>)}</div>}
      </div>
      <div className="detail-copy">
        <Link className="detail-category text-link" to={'/shop/' + product.category.slug}>{product.category.name}</Link>
        <h1>{product.name}</h1>
        {!!product.review_count && <a href="#reviews" className="rating"><Star size={16} fill="currentColor" /> {product.rating.toFixed(1)} · {product.review_count} {product.review_count === 1 ? 'review' : 'reviews'}</a>}
        <div className="detail-price">{variant ? money(variant.effective_price, product.currency) : 'Unavailable'} {variant?.sale_price && <del>{money(variant.price, product.currency)}</del>}</div>
        <p>{product.description}</p>
        <form className="detail-form" onSubmit={add}>
          {product.variants.length > 1 && <fieldset><legend>Size / option</legend><div className="variant-list">{product.variants.map(row => <button type="button" className="variant-button" key={row.id} aria-pressed={row.id === variantId} disabled={!row.stock} onClick={() => { setVariantId(row.id); setError('') }}>{row.label}</button>)}</div></fieldset>}
          <p className={variant?.stock ? 'stock-in' : 'muted'}>{variant?.stock ? (variant.stock <= 5 ? 'Only ' + variant.stock + ' left' : 'In stock') : 'Out of stock'}</p>
          <div className="detail-actions">
            <label><span className="sr-only">Quantity</span><input type="number" min="1" max={Math.min(variant?.stock || 1, 99)} value={quantity || ''} onChange={event => setQuantity(Number(event.target.value))} disabled={!variant?.stock} required /></label>
            <button className="button primary" disabled={!variant?.stock || busy || authLoading}><ShoppingBag size={18} />{busy ? 'Adding…' : 'Add to bag'}</button>
            <WishlistButton product={product} className="button outline detail-wishlist" />
          </div>
          <ErrorNote>{error}</ErrorNote>
        </form>
      </div>
    </div>
    <Reviews product={product} refreshProduct={reload} />
  </>
}

export function Product() {
  const { slug } = useParams()
  const request = useApi('/products/' + encodeURIComponent(slug))
  return <div className="shell page"><Content request={request}>{data => <Detail product={data} reload={request.reload} />}</Content></div>
}

