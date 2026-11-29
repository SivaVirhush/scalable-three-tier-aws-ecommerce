import { createContext, useContext, useEffect, useRef, useState } from 'react'
import { api, errorText, onSession, refresh, setToken } from '../api/client'
import { useApi } from '../api/useApi'

const StoreContext = createContext(null)
const key = 'form-field-guest-bag'
const emptyCart = { items: [], subtotal: 0, item_discount: 0, total: 0, currency: 'USD' }

function readGuest() {
  try {
    const data = JSON.parse(localStorage.getItem(key) || '[]')
    return Array.isArray(data) ? data.filter(item => Number.isInteger(item.variant_id) && Number.isInteger(item.quantity) && item.quantity > 0 && item.quantity <= 99) : []
  } catch {
    return []
  }
}

function guestCart(items) {
  const subtotal = items.reduce((sum, item) => sum + item.list_price * item.quantity, 0)
  const total = items.reduce((sum, item) => sum + item.price * item.quantity, 0)
  return { items, subtotal, item_discount: subtotal - total, total, currency: items[0]?.currency || 'USD' }
}

export function StoreProvider({ children }) {
  const storeInfo = useApi('/store')
  const [user, setUser] = useState(null)
  const [authLoading, setAuthLoading] = useState(true)
  const [guest, setGuest] = useState(readGuest)
  const [accountCart, setAccountCart] = useState(emptyCart)
  const [cartLoading, setCartLoading] = useState(false)
  const [cartError, setCartError] = useState('')
  const [wishlist, setWishlist] = useState([])
  const [notice, setNotice] = useState('')
  const noticeTimer = useRef(null)
  const owner = useRef(null)
  const userRef = useRef(null)
  const loadVersion = useRef(0)

  function notify(message) {
    setNotice(message)
    clearTimeout(noticeTimer.current)
    noticeTimer.current = setTimeout(() => setNotice(''), 3800)
  }

  function acceptUser(next) {
    if (userRef.current?.id !== next?.id) {
      owner.current = null
      loadVersion.current++
      setAccountCart(emptyCart)
      setCartLoading(next?.role === 'customer')
      setCartError('')
      setWishlist([])
    }
    userRef.current = next
    setUser(next)
  }

  useEffect(() => {
    onSession(acceptUser)
    refresh().catch(error => {
      if (error.response?.status !== 401) notify(errorText(error))
    }).finally(() => setAuthLoading(false))
    return () => clearTimeout(noticeTimer.current)
  }, [])

  function saveGuest(items) {
    localStorage.setItem(key, JSON.stringify(items))
    setGuest(items)
  }

  async function loadAccount(userId) {
    const version = ++loadVersion.current
    const current = () => version === loadVersion.current && userRef.current?.id === userId
    setCartLoading(true)
    setCartError('')
    const pending = readGuest()
    const cartWork = async () => {
      try {
        const response = pending.length
          ? await api.post('/cart/merge', { items: pending.map(({ variant_id, quantity }) => ({ variant_id, quantity })) })
          : await api.get('/cart')
        if (!current()) return
        setAccountCart(response.data)
        if (pending.length) {
          saveGuest([])
          if (response.data.skipped.length) notify('Some items in your guest bag were unavailable.')
        }
      } catch (error) {
        if (current()) setCartError(errorText(error))
      } finally {
        if (current()) setCartLoading(false)
      }
    }
    const wishlistWork = api.get('/wishlist').then(({ data }) => {
      if (current()) setWishlist(data)
    }).catch(error => {
      if (current()) notify(errorText(error))
    })
    await Promise.all([cartWork(), wishlistWork])
  }

  useEffect(() => {
    if (user?.role !== 'customer' || owner.current === user.id) return
    owner.current = user.id
    loadAccount(user.id)
  }, [user?.id, user?.role])

  async function signIn(mode, values, admin = false) {
    const { data } = await api.post('/auth/' + mode, values)
    if ((data.user.role === 'admin') !== admin) {
      await api.post('/auth/logout')
      setToken(null)
      acceptUser(null)
      throw new Error(admin ? 'Use an administrator account here.' : 'Use the admin sign-in for this account.')
    }
    setToken(data.access_token)
    acceptUser(data.user)
    return data.user
  }

  async function signOut() {
    await api.post('/auth/logout')
    setToken(null)
    acceptUser(null)
    setCartLoading(false)
  }

  async function addToCart(product, variant, quantity) {
    if (user?.role === 'admin') throw new Error('Sign in as a customer to shop.')
    if (user?.role === 'customer') {
      if (cartLoading || cartError) throw new Error('Wait for your shopping bag to finish loading, or retry from the bag.')
      const { data } = await api.post('/cart/items', { variant_id: variant.id, quantity })
      if (userRef.current?.id === user.id) setAccountCart(data)
    } else {
      const items = readGuest()
      const old = items.find(item => item.variant_id === variant.id)
      const next = quantity + (old?.quantity || 0)
      if (next > Math.min(variant.stock, 99)) throw new Error('There isn’t enough stock for that quantity.')
      const row = {
        id: variant.id, variant_id: variant.id, name: product.name, slug: product.slug, label: variant.label,
        image: product.images[0]?.path, currency: product.currency, quantity: next, stock: variant.stock,
        price: variant.effective_price, list_price: variant.price, available: true,
      }
      saveGuest([...items.filter(item => item.id !== row.id), row])
    }
    notify(product.name + ' added to your bag.')
  }

  async function setQuantity(id, quantity) {
    if (user?.role === 'customer') {
      const result = quantity > 0 ? await api.patch('/cart/items/' + id, { quantity }) : await api.delete('/cart/items/' + id)
      if (userRef.current?.id === user.id) setAccountCart(result.data)
    } else {
      saveGuest(guest.map(item => item.id === id ? { ...item, quantity } : item).filter(item => item.quantity > 0))
    }
  }

  async function toggleWishlist(product) {
    const saved = wishlist.some(item => item.id === product.id)
    const path = '/wishlist/items/' + product.id
    await (saved ? api.delete(path) : api.put(path))
    if (userRef.current?.id === user?.id) {
      setWishlist(items => saved ? items.filter(item => item.id !== product.id) : [...items.filter(item => item.id !== product.id), product])
    }
    notify(saved ? 'Removed from your wishlist.' : 'Saved to your wishlist.')
  }

  const cart = user?.role === 'customer' ? accountCart : guestCart(guest)
  const value = {
    user, authLoading, storeInfo: storeInfo.data, cart, cartLoading, cartError, wishlist, signIn, signOut,
    addToCart, setQuantity, toggleWishlist, notify, updateUser: acceptUser,
    retryCart: () => user && loadAccount(user.id),
    clearCart: () => setAccountCart(emptyCart),
    bagCount: cart.items.reduce((total, row) => total + row.quantity, 0),
  }
  return <StoreContext.Provider value={value}>
    {children}
    {notice && <div className="toast" role="status">{notice}</div>}
  </StoreContext.Provider>
}

export function useStore() {
  return useContext(StoreContext)
}
