import { useState } from 'react'
import { Search } from 'lucide-react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { useApi } from '../../api/useApi'
import { Content, Empty, ErrorNote, Pager } from '../../components/ui'
import { ProductGrid } from '../../components/ProductCard'
import { categories } from '../../layouts/StoreLayout'

function Filters({ params, category, onApply }) {
  const [error, setError] = useState('')
  const major = key => params.get(key) ? Number(params.get(key)) / 100 : ''
  function apply(event) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const min = form.get('min_price')
    const max = form.get('max_price')
    setError('')
    if (min && max && Number(min) > Number(max)) {
      setError('Minimum price must be at most the maximum price.')
      return
    }
    const next = new URLSearchParams()
    const search = form.get('search').trim()
    if (search) next.set('search', search)
    if (min) next.set('min_price', Math.round(Number(min) * 100))
    if (max) next.set('max_price', Math.round(Number(max) * 100))
    if (form.get('sort') !== 'newest') next.set('sort', form.get('sort'))
    onApply(form.get('category'), next)
  }
  return <>
    <form className="filter-panel" onSubmit={apply}>
      <label className="filter-search">Search products <span><Search size={17} /><input name="search" placeholder="Try trail sneaker" maxLength={120} defaultValue={params.get('search') || ''} /></span></label>
      <label>Category<select name="category" defaultValue={category || ''}><option value="">All categories</option>{categories.map(([slug, name]) => <option key={slug} value={slug}>{name}</option>)}</select></label>
      <label>Min price<input name="min_price" type="number" min="0" max="100000" step="0.01" placeholder="0" defaultValue={major('min_price')} /></label>
      <label>Max price<input name="max_price" type="number" min="0" max="100000" step="0.01" placeholder="Any" defaultValue={major('max_price')} /></label>
      <label>Sort by<select name="sort" defaultValue={params.get('sort') || 'newest'}><option value="newest">Newest</option><option value="popularity">Popularity</option><option value="price_asc">Price low to high</option><option value="price_desc">Price high to low</option></select></label>
      <button className="button primary">Apply filters</button>
    </form>
    <ErrorNote>{error}</ErrorNote>
  </>
}

export function Catalogue() {
  const { category } = useParams()
  const [params, setParams] = useSearchParams()
  const navigate = useNavigate()
  const found = categories.find(([slug]) => slug === category)
  const forwarded = new URLSearchParams(params)
  forwarded.set('limit', '12')
  if (category) forwarded.set('category', category)
  const request = useApi(!category || found ? '/products?' + forwarded : null)
  const apply = (slug, query) => navigate('/shop' + (slug ? '/' + slug : '') + (query.size ? '?' + query : ''))

  function changePage(page) {
    const next = new URLSearchParams(params)
    if (page === 1) next.delete('page')
    else next.set('page', page)
    setParams(next)
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  if (category && !found) return <div className="shell page"><Empty title="Category not found" link="/shop" action="Browse the shop" /></div>
  return <div className="shell page catalogue">
    <div className="breadcrumbs"><Link to="/">Home</Link><span>/</span><Link to="/shop">Shop</Link>{found && <><span>/</span><span>{found[1]}</span></>}</div>
    <h1>{found?.[1] || 'Shop all'}</h1>
    <Filters key={params.toString() + category} params={params} category={category} onApply={apply} />
    <Content request={request}>{data => <>
      <div className="result-header"><p>{data.total} {data.total === 1 ? 'product' : 'products'}</p>{(category || [...params].some(([key]) => key !== 'page')) && <Link className="text-link" to="/shop">Clear filters</Link>}</div>
      {data.items.length ? <ProductGrid products={data.items} /> : <Empty title="No matching products">Try a different search or a wider price range.</Empty>}
      <Pager page={data.page} total={data.total} limit={data.limit} onChange={changePage} />
    </>}</Content>
  </div>
}

