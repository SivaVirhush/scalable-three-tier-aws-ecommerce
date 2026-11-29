import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { useApi } from '../../api/useApi'
import { Badge, Content, ErrorNote, money, Picture } from '../../components/ui'
import { Heading, major, minor, PagedTable, SearchBar, useMutation } from './tools'

const defaultVariant = { sku: '', label: 'One size', price: null, sale_price: null, stock: 0, active: true }

function VariantFields({ variant, canSetStock }) {
  return <div className="admin-form-grid">
    <label>SKU<input name="sku" defaultValue={variant.sku} required maxLength={80} /></label>
    <label>Variant label<input name="label" defaultValue={variant.label} required maxLength={100} /></label>
    <label>Regular price<input name="price" type="number" defaultValue={major(variant.price)} required min="0.01" max="100000" step="0.01" /></label>
    <label>Sale price<input name="sale_price" type="number" defaultValue={major(variant.sale_price)} min="0.01" max="100000" step="0.01" /></label>
    {canSetStock && <label>Initial stock<input name="stock" type="number" defaultValue={variant.stock} required min="0" max="1000000" /></label>}
    <label className="check-field"><input type="checkbox" name="variant_active" defaultChecked={variant.active} /> Active variant</label>
  </div>
}

function variantValues(form) {
  const values = {
    sku: form.get('sku'), label: form.get('label'), price: minor(form.get('price')),
    sale_price: form.get('sale_price') ? minor(form.get('sale_price')) : null, active: form.has('variant_active'),
  }
  if (form.has('stock')) values.stock = Number(form.get('stock'))
  return values
}

function ProductForm({ product, categories, onSave }) {
  const navigate = useNavigate()
  const mutation = useMutation()
  const [images, setImages] = useState(() => product?.images.map(row => row.path).join('\n') || '')
  const [slug, setSlug] = useState(product?.slug || '')
  const [slugEdited, setSlugEdited] = useState(Boolean(product))
  const [name, setName] = useState(product?.name || '')
  const path = '/admin/products' + (product ? '/' + product.id : '')

  function submit(event) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const values = {
      name, slug, category_id: Number(form.get('category_id')), description: form.get('description'),
      active: form.has('active'), featured: form.has('featured'),
      images: images.split('\n').map(row => row.trim()).filter(Boolean).map((path, position) => ({ path, position, alt: name })),
    }
    if (!product) values.variants = [variantValues(form)]
    mutation.run(api => product ? api.patch(path, values) : api.post(path, values), result => {
      if (product) onSave()
      else navigate('/admin/products/' + result.id, { replace: true })
    })
  }

  function archive() {
    if (window.confirm('Archive this product and remove it from the storefront?'))
      mutation.run(api => api.delete(path), onSave, 'Product archived.')
  }

  return <form className="panel stack" onSubmit={submit}>
    <h2>Product details</h2>
    <div className="admin-form-grid">
      <label>Name<input name="name" value={name} onChange={event => { const value = event.target.value; setName(value); if (!slugEdited) setSlug(value.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '')) }} required maxLength={150} /></label>
      <label>Slug<input name="slug" value={slug} onChange={event => { setSlugEdited(true); setSlug(event.target.value) }} pattern="[a-z0-9]+(-[a-z0-9]+)*" required maxLength={120} /></label>
      <label>Category<select name="category_id" defaultValue={product?.category.id || ''} required><option value="" disabled>Choose a category</option>{categories.map(row => <option key={row.id} value={row.id}>{row.name}</option>)}</select></label>
      <div className="actions"><label className="check-field"><input type="checkbox" name="active" defaultChecked={product?.active ?? true} /> Active</label><label className="check-field"><input type="checkbox" name="featured" defaultChecked={product?.featured} /> Featured</label></div>
    </div>
    <label>Description<textarea name="description" defaultValue={product?.description} required maxLength={6000} rows={4} /></label>
    <label>Image paths or HTTPS URLs<textarea value={images} onChange={event => setImages(event.target.value)} rows={3} placeholder="/images/clothing-0.jpg" /><small>Enter one URL per line, in display order.</small></label>
    {!product && <fieldset className="stack"><legend>First variant</legend><VariantFields variant={defaultVariant} canSetStock /></fieldset>}
    <ErrorNote>{mutation.error}</ErrorNote>
    <div className="actions"><button className="button primary" disabled={mutation.busy}>{product ? 'Save product' : 'Create product'}</button>{product?.active && <button type="button" className="button outline" disabled={mutation.busy} onClick={archive}>Archive product</button>}</div>
  </form>
}

function VariantForm({ variant, product, onSave }) {
  const mutation = useMutation()
  const newVariant = !variant
  const path = '/admin/products/' + product.id + '/variants' + (variant ? '/' + variant.id : '')
  function submit(event) {
    event.preventDefault()
    const values = variantValues(new FormData(event.currentTarget))
    mutation.run(api => newVariant ? api.post(path, values) : api.patch(path, values), onSave, 'Variant saved.')
  }
  return <form onSubmit={submit} className="panel stack">
    <h3>{variant?.label || 'Add variant'}</h3>
    <VariantFields variant={variant || defaultVariant} canSetStock={newVariant} />
    {variant && <p className="muted">Stock on hand {variant.stock} · <Link className="text-link" to={'/admin/inventory/' + variant.id}>Adjust inventory</Link></p>}
    <ErrorNote>{mutation.error}</ErrorNote><div><button className="button outline" disabled={mutation.busy}>{newVariant ? 'Add variant' : 'Save variant'}</button></div>
  </form>
}

const columns = [
  ['Product', item => <Link className="admin-product-link text-link" to={'/admin/products/' + item.id}><span><Picture src={item.images[0]?.path} /></span>{item.name}</Link>],
  ['Category', item => item.category.name], ['Price', item => item.price == null ? '—' : money(item.price, item.currency)],
  ['Variants', item => item.variants.length], ['Status', item => <Badge value={item.active ? 'active' : 'archived'} />],
]

export function AdminProducts() {
  const [search, setSearch] = useState('')
  const path = '/admin/products?search=' + encodeURIComponent(search)
  return <div className="stack"><Heading title="Products" add="/admin/products/new" addLabel="Add product" />
    <SearchBar label="Search products" onChange={setSearch} /><PagedTable key={path} path={path} columns={columns} empty="No products found" />
  </div>
}

export function AdminProduct({ create = false }) {
  const { id } = useParams()
  const product = useApi(create ? null : '/admin/products/' + encodeURIComponent(id))
  const categories = useApi('/admin/categories')
  const form = (row, options) => <>
    <Heading title={row?.name || 'Add product'} back="/admin/products" />
    <ProductForm product={row} categories={options} onSave={product.reload} />
    {row && <div className="stack"><h2>Variants</h2><div className="two-cards">{row.variants.map(variant => <VariantForm key={variant.id} variant={variant} product={row} onSave={product.reload} />)}<VariantForm product={row} onSave={product.reload} /></div></div>}
  </>
  return <div className="stack"><Content request={categories}>{options => create ? form(null, options) : <Content request={product}>{row => form(row, options)}</Content>}</Content></div>
}
