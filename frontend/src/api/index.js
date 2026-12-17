import axios from 'axios'
import { ElMessage } from 'element-plus'

const TOKEN_KEY = 'minibi_token'

export const getToken = () => localStorage.getItem(TOKEN_KEY) || ''
export const setToken = (t) => localStorage.setItem(TOKEN_KEY, t)
export const clearToken = () => localStorage.removeItem(TOKEN_KEY)

// 裸 fetch（SSE 流式）手动附加鉴权头时使用
export const authHeaders = () => ({
  'Content-Type': 'application/json',
  Authorization: `Bearer ${getToken()}`,
})

const api = axios.create({ baseURL: '/api', timeout: 120000 })

api.interceptors.request.use((cfg) => {
  const t = getToken()
  if (t) cfg.headers.Authorization = `Bearer ${t}`
  return cfg
})

api.interceptors.response.use(
  (resp) => resp.data,
  (err) => {
    if (err.response?.status === 401 && !location.hash.startsWith('#/login')) {
      clearToken()
      ElMessage.warning('登录已过期，请重新登录')
      location.hash = '#/login'
      return Promise.reject(err)
    }
    const detail = err.response?.data?.detail || err.message || '请求失败'
    ElMessage.error(String(detail).slice(0, 300))
    return Promise.reject(err)
  },
)

export default api
