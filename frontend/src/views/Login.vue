<template>
  <div class="login-page">
    <!-- 极光背景层 -->
    <div class="aurora" aria-hidden="true">
      <span class="blob b1" />
      <span class="blob b2" />
      <span class="blob b3" />
      <span class="grid-overlay" />
    </div>

    <div class="login-wrap">
      <!-- 品牌宣言区（宽屏显示） -->
      <section class="hero">
        <div class="hero-brand">
          <img v-if="brand.logo" :src="brand.logo" alt="logo" />
          <span v-else class="hero-mark">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
              <path d="M4 20V10" /><path d="M10 20V4" /><path d="M16 20v-7" /><path d="M22 20H2" />
            </svg>
          </span>
          <b>{{ brand.app_name || 'MiniBI' }}</b>
        </div>
        <h1 class="hero-title">
          让数据<br /><em>开口说话</em>
        </h1>
        <p class="hero-sub">连接数据源，用自然语言提问，<br />把洞见装进每一块看板。</p>
        <ul class="hero-points">
          <li><i />自然语言生成 SQL 与图表</li>
          <li><i />拖拽式报表设计器</li>
          <li><i />定时订阅，主动推送洞察</li>
        </ul>
      </section>

      <!-- 登录卡 -->
      <section class="login-card">
        <div class="lc-head">
          <h2>{{ tab === 'login' ? '欢迎回来' : '创建账号' }}</h2>
          <p>{{ tab === 'login' ? '登录以继续你的工作台' : '注册后即刻开始使用' }}</p>
        </div>
        <el-tabs v-model="tab" stretch>
          <el-tab-pane label="登录" name="login">
            <el-form :model="loginForm" @submit.prevent="doLogin">
              <el-form-item>
                <el-input v-model="loginForm.account" size="large" placeholder="用户名 / 邮箱" prefix-icon="User" clearable @keyup.enter="doLogin" />
              </el-form-item>
              <el-form-item>
                <el-input v-model="loginForm.password" size="large" type="password" placeholder="密码" prefix-icon="Lock" show-password @keyup.enter="doLogin" />
              </el-form-item>
              <el-button class="lc-submit" type="primary" size="large" :loading="busy" @click="doLogin">登 录</el-button>
            </el-form>
          </el-tab-pane>
          <el-tab-pane v-if="brand.allow_registration" label="注册" name="register">
            <el-form :model="regForm" @submit.prevent="doRegister">
              <el-form-item>
                <el-input v-model="regForm.email" size="large" placeholder="邮箱（用于登录）" prefix-icon="Message" clearable />
              </el-form-item>
              <el-form-item>
                <el-input v-model="regForm.username" size="large" placeholder="显示名称（可选，默认邮箱前缀）" prefix-icon="User" clearable />
              </el-form-item>
              <el-form-item>
                <el-input v-model="regForm.password" size="large" type="password" placeholder="密码（至少 6 位）" prefix-icon="Lock" show-password />
              </el-form-item>
              <el-form-item>
                <el-input v-model="regForm.confirm" size="large" type="password" placeholder="确认密码" prefix-icon="Lock" show-password @keyup.enter="doRegister" />
              </el-form-item>
              <el-button class="lc-submit" type="primary" size="large" :loading="busy" @click="doRegister">注册并登录</el-button>
            </el-form>
          </el-tab-pane>
        </el-tabs>
      </section>
    </div>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import api, { setToken } from '../api'
import { setUser } from '../store/user'
import { brand, loadBrand } from '../store/theme'

const router = useRouter()
const tab = ref('login')
const busy = ref(false)

const loginForm = reactive({ account: '', password: '' })
const regForm = reactive({ email: '', username: '', password: '', confirm: '' })

const EMAIL_RE = /^[\w.+-]+@[\w-]+(\.[\w-]+)+$/

async function doLogin() {
  if (!loginForm.account || !loginForm.password) return ElMessage.warning('请输入账号和密码')
  busy.value = true
  try {
    const res = await api.post('/auth/login', loginForm)
    setToken(res.token)
    setUser(res.user)
    ElMessage.success(`欢迎回来，${res.user.username}`)
    router.push('/dashboards')
  } finally {
    busy.value = false
  }
}

async function doRegister() {
  if (!EMAIL_RE.test(regForm.email.trim())) return ElMessage.warning('请输入正确的邮箱格式')
  if (regForm.password.length < 6) return ElMessage.warning('密码至少 6 位')
  if (regForm.password !== regForm.confirm) return ElMessage.warning('两次输入的密码不一致')
  busy.value = true
  try {
    const res = await api.post('/auth/register', {
      email: regForm.email.trim(),
      username: regForm.username.trim() || undefined,
      password: regForm.password,
    })
    setToken(res.token)
    setUser(res.user)
    ElMessage.success('注册成功，已自动登录')
    router.push('/dashboards')
  } finally {
    busy.value = false
  }
}

onMounted(loadBrand)
</script>

<style scoped>
.login-page {
  position: relative;
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
  background: #0a0d16;
}

/* ---- 极光背景 ---- */
.aurora { position: absolute; inset: 0; overflow: hidden; }
.blob {
  position: absolute;
  border-radius: 50%;
  filter: blur(90px);
  opacity: 0.55;
  will-change: transform;
}
.b1 {
  width: 46vw; height: 46vw;
  left: -12vw; top: -14vh;
  background: radial-gradient(circle at 30% 30%, #5b4ce4, transparent 65%);
  animation: drift1 22s ease-in-out infinite alternate;
}
.b2 {
  width: 40vw; height: 40vw;
  right: -10vw; top: 8vh;
  background: radial-gradient(circle at 60% 40%, #2563eb, transparent 65%);
  animation: drift2 26s ease-in-out infinite alternate;
}
.b3 {
  width: 36vw; height: 36vw;
  left: 32vw; bottom: -22vh;
  background: radial-gradient(circle at 50% 50%, #8b5cf6, transparent 65%);
  opacity: 0.4;
  animation: drift3 30s ease-in-out infinite alternate;
}
@keyframes drift1 { to { transform: translate(9vw, 7vh) scale(1.15); } }
@keyframes drift2 { to { transform: translate(-7vw, 10vh) scale(1.1); } }
@keyframes drift3 { to { transform: translate(-10vw, -6vh) scale(1.2); } }
.grid-overlay {
  position: absolute; inset: 0;
  background-image:
    linear-gradient(rgba(255, 255, 255, 0.035) 1px, transparent 1px),
    linear-gradient(90deg, rgba(255, 255, 255, 0.035) 1px, transparent 1px);
  background-size: 44px 44px;
  mask-image: radial-gradient(ellipse 90% 80% at 50% 40%, #000 30%, transparent 75%);
}

/* ---- 布局 ---- */
.login-wrap {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: center;
  gap: clamp(48px, 8vw, 128px);
  padding: 40px 24px;
  animation: rise 0.7s cubic-bezier(0.22, 0.61, 0.36, 1) both;
}
@keyframes rise {
  from { opacity: 0; transform: translateY(22px); }
  to { opacity: 1; transform: none; }
}

/* ---- 品牌宣言 ---- */
.hero { max-width: 460px; color: #e8ebf4; }
.hero-brand { display: flex; align-items: center; gap: 10px; font-size: 17px; margin-bottom: 40px; }
.hero-brand img { width: 34px; height: 34px; object-fit: contain; border-radius: 8px; }
.hero-mark {
  width: 34px; height: 34px;
  display: grid; place-items: center;
  border-radius: 10px;
  background: linear-gradient(135deg, #8183f8, #5b4ce4);
  box-shadow: 0 6px 18px -4px rgba(106, 99, 240, 0.6);
  color: #fff;
}
.hero-title {
  font-size: clamp(40px, 4.6vw, 58px);
  font-weight: 750;
  line-height: 1.12;
  letter-spacing: -0.03em;
  margin: 0 0 22px;
  color: #fff;
}
.hero-title em {
  font-style: normal;
  background: linear-gradient(92deg, #a3a8fc 0%, #8183f8 45%, #38bdf8 100%);
  -webkit-background-clip: text;
  background-clip: text;
  -webkit-text-fill-color: transparent;
}
.hero-sub { font-size: 15.5px; line-height: 1.9; color: #9aa3bc; margin: 0 0 34px; }
.hero-points { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 13px; }
.hero-points li { display: flex; align-items: center; gap: 11px; font-size: 14px; color: #c3c9dc; }
.hero-points i {
  width: 7px; height: 7px; flex: none;
  border-radius: 50%;
  background: linear-gradient(135deg, #8183f8, #38bdf8);
  box-shadow: 0 0 10px rgba(129, 131, 248, 0.9);
}
@media (max-width: 940px) { .hero { display: none; } }

/* ---- 玻璃拟态登录卡 ---- */
.login-card {
  width: 400px;
  padding: 34px 36px 26px;
  border-radius: 20px;
  background: rgba(19, 23, 38, 0.62);
  border: 1px solid rgba(255, 255, 255, 0.09);
  backdrop-filter: blur(20px) saturate(1.3);
  -webkit-backdrop-filter: blur(20px) saturate(1.3);
  box-shadow: 0 24px 70px -12px rgba(0, 0, 0, 0.55), inset 0 1px 0 rgba(255, 255, 255, 0.06);
}
.lc-head { margin-bottom: 18px; }
.lc-head h2 { margin: 0 0 6px; font-size: 22px; font-weight: 700; letter-spacing: -0.01em; color: #fff; }
.lc-head p { margin: 0; font-size: 13px; color: #8a91a3; }

.login-card :deep(.el-tabs__nav-wrap::after) { background: rgba(255, 255, 255, 0.08); }
.login-card :deep(.el-tabs__item) { color: #8a91a3; font-size: 14px; }
.login-card :deep(.el-tabs__item.is-active) { color: #fff; }
.login-card :deep(.el-tabs__active-bar) { background: linear-gradient(90deg, #8183f8, #5b4ce4); height: 3px; border-radius: 2px; }
.login-card :deep(.el-input__wrapper) {
  background: rgba(255, 255, 255, 0.05);
  box-shadow: 0 0 0 1px rgba(255, 255, 255, 0.1) inset;
  border-radius: 10px;
}
.login-card :deep(.el-input__wrapper:hover) { box-shadow: 0 0 0 1px rgba(129, 131, 248, 0.55) inset; }
.login-card :deep(.el-input__wrapper.is-focus) {
  box-shadow: 0 0 0 1px #8183f8 inset, 0 0 0 4px rgba(106, 99, 240, 0.18) !important;
}
.login-card :deep(.el-input__inner) { color: #eef0f8; }
.login-card :deep(.el-input__inner::placeholder) { color: #5d6478; }
.login-card :deep(.el-input__prefix), .login-card :deep(.el-input__suffix) { color: #5d6478; }

.lc-submit {
  width: 100%;
  margin-top: 4px;
  font-size: 15px;
  letter-spacing: 0.15em;
  border-radius: 10px;
}
</style>
