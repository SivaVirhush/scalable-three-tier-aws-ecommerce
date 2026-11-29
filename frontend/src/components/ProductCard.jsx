import { useState } from 'react'
import { Heart, Star } from 'lucide-react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { useStore } from '../app/store'
import { errorText } from '../api/client'
import { money, Picture } from './ui'

export function WishlistButton({ product, className = 'product-heart' }) {
  const { user, wishlist, toggleWishlist, notify, authLoading } = useStore()
  const [working, setWorking] = useState(false)
  const navigate = useNavigate()
  const location = useLocation()
  const saved = wishlist.some(item => item.id === product.id)

  async function toggle() {
    if (user?.role !== 'customer') {
      navigate('/login', { state: { from: location.pathname + location.search } })
      return
    }
    setWorking(true)
    try { await toggleWishlist(product) }
    catch (error) { notify(errorText(error)) }
    finally { setWorking(false) }
  }

  return <button type="button" className={className + (saved ? ' saved' : '')} aria-label={(saved ? 'Remove ' : 'Save ') + product.name + (saved ? ' from wishlist' : ' to wishlist')} aria-pressed={saved} onClick={toggle} disabled={working || authLoading}>
    <Heart size={19} fill={saved ? 'currentColor' : 'none'} />
  </button>
}

export function ProductCard({ product }) {
  const asset = product.images[0]
  const sale = product.list_price > product.price && product.price != null
  return <article className="product-card">
    <div className="product-media">
      <Link to={'/products/' + product.slug} aria-label={product.name}><Picture src={asset?.path} alt={asset?.alt || product.name} /></Link>
      {sale && <span className="sale-tag">Sale</span>}
      <WishlistButton product={product} />
    </div>
    <div className="product-meta">
      <div className="product-eyebrow"><span>{product.category.name}</span>{product.review_count > 0 && <span className="rating"><Star size={13} fill="currentColor" />{product.rating.toFixed(1)}</span>}</div>
      <Link className="product-title" to={'/products/' + product.slug}>{product.name}</Link>
      <div className="price">{product.price == null ? 'Unavailable' : money(product.price, product.currency)} {sale && <del>{money(product.list_price, product.currency)}</del>}</div>
    </div>
  </article>
}

export function ProductGrid({ products }) {
  return <div className="product-grid">{products.map(product => <ProductCard key={product.id} product={product} />)}</div>
}

