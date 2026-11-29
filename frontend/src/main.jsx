import { createRoot } from 'react-dom/client'
import { BrowserRouter, Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { useEffect } from 'react'
import '@fontsource-variable/manrope'
import '@fontsource-variable/dm-sans'
import './styles.css'
import { StoreProvider } from './app/store'
import { Empty, RequireRole } from './components/ui'
import { StoreLayout } from './layouts/StoreLayout'
import { Home } from './features/storefront/Home'
import { Catalogue } from './features/storefront/Catalogue'
import { Product } from './features/storefront/Product'
import { SignIn } from './features/auth/SignIn'
import { AccountLayout, Addresses, Profile, Wishlist } from './features/account/Account'
import { Cart } from './features/cart/Cart'
import { Checkout } from './features/checkout/Checkout'
import { OrderDetail, OrderHistory } from './features/orders/Orders'
import { AdminLayout } from './features/admin/AdminLayout'
import { AdminProducts, AdminProduct } from './features/admin/Products'
import { AdminCategories, AdminCustomer, AdminCustomers, AdminDashboard, AdminInventory, AdminOrder, AdminOrders, AdminSales, AdminStock } from './features/admin/Operations'
import { AdminCoupon, AdminCoupons, AdminReviews } from './features/admin/Marketing'

function ScrollToTop() {
  const { pathname } = useLocation()
  useEffect(() => { window.scrollTo(0, 0) }, [pathname])
  return null
}

function App() {
  return <BrowserRouter><StoreProvider><ScrollToTop /><Routes>
    <Route element={<StoreLayout />}>
      <Route index element={<Home />} />
      <Route path="shop/:category?" element={<Catalogue />} />
      <Route path="products/:slug" element={<Product />} />
      <Route path="login" element={<SignIn />} />
      <Route path="register" element={<SignIn register />} />
      <Route path="cart" element={<Cart />} />
      <Route path="checkout" element={<RequireRole><Checkout /></RequireRole>} />
      <Route path="wishlist" element={<RequireRole><Wishlist /></RequireRole>} />
      <Route path="orders/:id/confirmation" element={<RequireRole><OrderDetail confirmation /></RequireRole>} />
      <Route path="account" element={<RequireRole><AccountLayout /></RequireRole>}>
        <Route index element={<Navigate to="profile" replace />} />
        <Route path="profile" element={<Profile />} />
        <Route path="addresses" element={<Addresses />} />
        <Route path="orders" element={<OrderHistory />} />
        <Route path="orders/:id" element={<OrderDetail />} />
      </Route>
      <Route path="*" element={<div className="shell page"><Empty title="Page not found" link="/" action="Back to the store" /></div>} />
    </Route>
    <Route path="admin/login" element={<SignIn admin />} />
    <Route path="admin" element={<RequireRole role="admin"><AdminLayout /></RequireRole>}>
      <Route index element={<AdminDashboard />} />
      <Route path="products" element={<AdminProducts />} />
      <Route path="products/new" element={<AdminProduct create />} />
      <Route path="products/:id" element={<AdminProduct />} />
      <Route path="categories" element={<AdminCategories />} />
      <Route path="inventory" element={<AdminInventory />} />
      <Route path="inventory/:id" element={<AdminStock />} />
      <Route path="orders" element={<AdminOrders />} />
      <Route path="orders/:id" element={<AdminOrder />} />
      <Route path="customers" element={<AdminCustomers />} />
      <Route path="customers/:id" element={<AdminCustomer />} />
      <Route path="coupons" element={<AdminCoupons />} />
      <Route path="coupons/new" element={<AdminCoupon create />} />
      <Route path="coupons/:id" element={<AdminCoupon />} />
      <Route path="reviews" element={<AdminReviews />} />
      <Route path="sales" element={<AdminSales />} />
      <Route path="*" element={<Empty title="Admin page not found" link="/admin" action="Back to overview" />} />
    </Route>
  </Routes></StoreProvider></BrowserRouter>
}

createRoot(document.getElementById('root')).render(<App />)

