import { useState } from 'react'
import { BarChart3, ClipboardList, Grid2X2, LayoutDashboard, LogOut, Package, Shirt, Star, Tag, UsersRound } from 'lucide-react'
import { Link, NavLink, Outlet, useNavigate } from 'react-router-dom'
import { errorText } from '../../api/client'
import { useStore } from '../../app/store'
import { ErrorNote } from '../../components/ui'
import { Wordmark } from '../../layouts/StoreLayout'

const links = [
  ['', 'Overview', LayoutDashboard], ['/products', 'Products', Shirt], ['/categories', 'Categories', Grid2X2],
  ['/inventory', 'Inventory', Package], ['/orders', 'Orders', ClipboardList], ['/customers', 'Customers', UsersRound],
  ['/coupons', 'Coupons', Tag], ['/reviews', 'Reviews', Star], ['/sales', 'Sales', BarChart3],
]

export function AdminLayout() {
  const { user, signOut } = useStore()
  const navigate = useNavigate()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function logout() {
    setBusy(true)
    try { await signOut(); navigate('/admin/login') }
    catch (error) { setError(errorText(error)); setBusy(false) }
  }
  return <div className="admin-shell">
    <aside className="admin-sidebar">
      <Wordmark /><p className="admin-caption">Store management</p>
      <nav aria-label="Admin navigation">{links.map(([path, title, Icon]) =>
        <NavLink key={path} end={!path} to={'/admin' + path}><Icon size={19} />{title}</NavLink>)}</nav>
    </aside>
    <div className="admin-body">
      <header className="admin-top"><span>{user.name}</span><Link className="text-link" to="/">View store</Link><button className="text-button" disabled={busy} onClick={logout}><LogOut size={17} /> Sign out</button></header>
      <div className="admin-content"><ErrorNote>{error}</ErrorNote><Outlet /></div>
    </div>
  </div>
}

