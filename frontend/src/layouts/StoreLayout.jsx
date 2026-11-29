import { useState } from 'react'
import { Heart, Menu, Mountain, Search, ShoppingBag, UserRound, X } from 'lucide-react'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { useStore } from '../app/store'
import { money } from '../components/ui'

export const categories = [
  ['clothing', 'Clothing'], ['footwear', 'Footwear'], ['watches', 'Watches'], ['bags-backpacks', 'Bags & Backpacks'],
]

export function Wordmark() {
  return <Link to="/" className="wordmark" aria-label="Form and Field home"><Mountain size={29} strokeWidth={2.4} /><span>form<span className="wordmark-join">&</span>field</span></Link>
}

export function StoreLayout() {
  const { user, bagCount, storeInfo } = useStore()
  const { pathname } = useLocation()
  const navigate = useNavigate()
  const [open, setOpen] = useState('')
  const [query, setQuery] = useState('')
  const close = () => setOpen('')

  function search(event) {
    event.preventDefault()
    navigate(query.trim() ? '/shop?search=' + encodeURIComponent(query.trim()) : '/shop')
    close()
  }

  return <>
    <a className="skip-link" href="#main">Skip to content</a>
    <div className="announcement">{storeInfo ? storeInfo.shipping_fee === 0 || storeInfo.free_shipping_minimum === 0 ? 'Free shipping on all orders' : 'Free shipping on orders of ' + money(storeInfo.free_shipping_minimum, storeInfo.currency) + ' or more' : 'Shop Form & Field online'}</div>
    <header className="site-header">
      <div className="shell header-row">
        <button className="icon-button menu-button" aria-label="Toggle menu" aria-expanded={open === 'menu'} onClick={() => setOpen(open === 'menu' ? '' : 'menu')}>{open === 'menu' ? <X /> : <Menu />}</button>
        <Wordmark />
        <nav className="desktop-nav" aria-label="Shop categories">
          <NavLink to="/shop" end>Shop All</NavLink>
          {categories.map(([slug, name]) => <NavLink key={slug} to={'/shop/' + slug}>{name}</NavLink>)}
        </nav>
        <div className="nav-icons">
          <button className="icon-button" aria-label="Search" aria-expanded={open === 'search'} onClick={() => setOpen(open === 'search' ? '' : 'search')}><Search /></button>
          <Link className="icon-button nav-account" to={user?.role === 'admin' ? '/admin' : user ? '/account/profile' : '/login'} aria-label="Account" onClick={close}><UserRound /></Link>
          <Link className="icon-button nav-wishlist" to="/wishlist" aria-label="Wishlist" onClick={close}><Heart /></Link>
          <Link className="icon-button bag-icon" to="/cart" aria-label={'Shopping bag, ' + bagCount + (bagCount === 1 ? ' item' : ' items')} onClick={close}><ShoppingBag />{bagCount > 0 && <span>{bagCount}</span>}</Link>
        </div>
      </div>
      {open === 'search' && <form className="shell header-search" onSubmit={search}>
        <label className="sr-only" htmlFor="header-search">Search products</label><input id="header-search" autoFocus value={query} onChange={event => setQuery(event.target.value)} placeholder="Search the collection" maxLength={120} />
        <button className="button primary">Search</button><button type="button" className="icon-button" aria-label="Close search" onClick={close}><X /></button>
      </form>}
      {open === 'menu' && <nav className="shell mobile-nav" aria-label="Mobile navigation">
        <Link to="/shop" onClick={close}>Shop All</Link>{categories.map(([slug, name]) => <Link key={slug} to={'/shop/' + slug} onClick={close}>{name}</Link>)}
        <Link to="/wishlist" onClick={close}>Wishlist</Link><Link to={user?.role === 'admin' ? '/admin' : user ? '/account/profile' : '/login'} onClick={close}>Account</Link>
      </nav>}
    </header>
    <main id="main" key={pathname}><Outlet /></main>
    <footer className="site-footer">
      <div className="shell footer-content">
        <div><Wordmark /><p>Considered essentials for the places life takes you.</p></div>
        <div><h2>Shop</h2>{categories.map(([slug, name]) => <Link key={slug} to={'/shop/' + slug}>{name}</Link>)}</div>
        <div><h2>Account</h2><Link to="/account/profile">My account</Link><Link to="/account/orders">Order history</Link><Link to="/wishlist">Wishlist</Link></div>
        <div><h2>Store</h2><Link to="/shop">Browse catalogue</Link><Link to="/admin">Store administration</Link></div>
      </div>
      <div className="shell footer-bottom">© {new Date().getFullYear()} Form & Field</div>
    </footer>
  </>
}
