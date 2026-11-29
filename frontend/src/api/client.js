import axios from 'axios'

const baseURL = import.meta.env.VITE_API_URL || (import.meta.env.MODE === 'development'
  ? 'http://localhost:8000/api/v1'
  : '/api/v1')
export const api = axios.create({ baseURL, withCredentials: true, timeout: 15000 })
let token = null
let refreshRequest = null
let receiveSession = () => {}

export function onSession(callback) {
  receiveSession = callback
}

export function setToken(value) {
  token = value
}

export async function refresh() {
  if (!refreshRequest) {
    refreshRequest = api.post('/auth/refresh').then(({ data }) => {
      setToken(data.access_token)
      receiveSession(data.user)
      return data.user
    }).catch((error) => {
      if (error.response?.status === 401) {
        setToken(null)
        receiveSession(null)
      }
      throw error
    }).finally(() => { refreshRequest = null })
  }
  return refreshRequest
}

api.interceptors.request.use((config) => {
  if (token) config.headers.Authorization = 'Bearer ' + token
  return config
})

api.interceptors.response.use((response) => response, async (error) => {
  const config = error.config
  if (error.response?.status === 401 && config && !config.url.startsWith('/auth/') && token && !config.retried) {
    config.retried = true
    await refresh()
    return api(config)
  }
  throw error
})

export function errorText(error) {
  const data = error?.response?.data
  if (data?.errors?.length) return data.errors.map(({ field, message }) => field.split('.').at(-1).replaceAll('_', ' ') + ' — ' + message.replace(/^Value error, /, '')).join(' ')
  return typeof data?.detail === 'string' ? data.detail : 'We couldn’t complete that request. Please try again.'
}

