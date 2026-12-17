<template>
  <div class="page subs-page">
    <div class="page-header">
      <div>
        <h2 class="page-title">订阅推送</h2>
        <div class="page-sub">定时将报表以 Excel / PDF / 图片附件推送到邮箱或企微机器人</div>
      </div>
      <el-button type="primary" @click="openEdit(null)">＋ 新建订阅</el-button>
    </div>

    <div class="table-card">
      <el-table :data="list" style="width: 100%">
        <el-table-column prop="name" label="订阅名称" min-width="140" />
        <el-table-column label="报表" min-width="140">
          <template #default="{ row }">{{ dashName(row.dashboard_id) }}</template>
        </el-table-column>
        <el-table-column label="推送计划" width="130" class-name="time-col">
          <template #default="{ row }">{{ scheduleLabel(row.schedule) }}</template>
        </el-table-column>
        <el-table-column label="附件" width="130">
          <template #default="{ row }">
            <div class="fmt-tags">
              <el-tag v-for="f in row.formats" :key="f" size="small" effect="plain">{{ FORMAT_LABEL[f] }}</el-tag>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="渠道 / 接收方" min-width="200">
          <template #default="{ row }">
            <div v-if="row.channels.includes('email')" class="chan-line"><AppIcon name="mail" :size="13" class="chan-ico" />{{ row.emails }}</div>
            <div v-if="row.channels.includes('wecom')" class="chan-line tips"><AppIcon name="robot" :size="13" class="chan-ico" />企微机器人</div>
            <div v-if="row.channels.includes('dingtalk')" class="chan-line tips"><AppIcon name="bell" :size="13" class="chan-ico" />钉钉机器人</div>
            <div v-if="row.channels.includes('feishu')" class="chan-line tips"><AppIcon name="feather" :size="13" class="chan-ico" />飞书机器人</div>
          </template>
        </el-table-column>
        <el-table-column label="状态" min-width="200">
          <template #default="{ row }">
            <el-tag :type="row.enabled ? 'success' : 'info'" size="small" effect="light" round>{{ row.enabled ? '启用' : '停用' }}</el-tag>
            <span class="tips last-status">{{ row.last_status || '尚未推送' }}</span>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="220" fixed="right">
          <template #default="{ row }">
            <el-button size="small" type="primary" plain :loading="runningId === row.id" @click="runNow(row)">立即发送</el-button>
            <el-button size="small" @click="openEdit(row)">编辑</el-button>
            <el-button size="small" type="danger" plain @click="remove(row)">删除</el-button>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无订阅，点击右上角「新建订阅」创建" :image-size="100" />
        </template>
      </el-table>
    </div>

    <el-dialog v-model="dlg" :title="form.id ? '编辑订阅' : '新建订阅'" width="640px" top="6vh">
      <el-form label-position="top">
        <el-form-item label="订阅名称">
          <el-input v-model="form.name" placeholder="如：经营日报" maxlength="50" />
        </el-form-item>
        <el-form-item label="报表">
          <el-select v-model="form.dashboard_id" style="width: 100%">
            <el-option v-for="d in dashboards" :key="d.id" :value="d.id" :label="d.name" />
          </el-select>
        </el-form-item>
        <el-form-item label="推送计划">
          <div style="display: flex; gap: 10px; align-items: center; width: 100%">
            <el-radio-group v-model="form.schedule.type">
              <el-radio-button value="daily">每天</el-radio-button>
              <el-radio-button value="weekly">每周</el-radio-button>
            </el-radio-group>
            <el-select v-if="form.schedule.type === 'weekly'" v-model="form.schedule.weekday" style="width: 100px">
              <el-option v-for="(w, i) in WEEK_LABELS" :key="i" :label="w" :value="i" />
            </el-select>
            <el-time-picker v-model="form.schedule.time" format="HH:mm" value-format="HH:mm" placeholder="时间" style="width: 120px" />
          </div>
          <div class="tips">服务需保持运行；到点自动推送（如 每天 08:30）</div>
        </el-form-item>
        <el-form-item v-if="paramDefs.length" label="数据集参数（参数化 SQL / 存储过程数据集）">
          <div v-for="d in paramDefs" :key="`${d.ds.id}.${d.p.name}`" class="row-line" style="margin-bottom: 6px">
            <el-tag style="flex: none">{{ d.ds.name }} · {{ d.p.name }}</el-tag>
            <el-input
              v-model="paramEntry(d.ds.id, d.p.name).value"
              :placeholder="d.p.value ? `默认 ${d.p.value}；支持 {today} {month_start} 等` : '留空用默认；支持 {today} {yesterday} {month_start} {month_end} {last_month_start} {last_month_end} {year_start}'"
              style="flex: 1"
            />
          </div>
          <div class="tips">动态日期 token 推送时自动替换为当天对应的日期（如 {month_start} = 当月 1 号），日报每天自动用当期区间</div>
        </el-form-item>
        <el-form-item label="附件格式">
          <el-checkbox-group v-model="form.formats">
            <el-checkbox value="excel">Excel</el-checkbox>
            <el-checkbox value="pdf">PDF</el-checkbox>
            <el-checkbox value="png">图表图片</el-checkbox>
          </el-checkbox-group>
        </el-form-item>
        <el-form-item label="推送渠道">
          <el-checkbox-group v-model="form.channels">
            <el-checkbox value="email">邮件</el-checkbox>
            <el-checkbox value="wecom">企微机器人</el-checkbox>
            <el-checkbox value="dingtalk">钉钉机器人</el-checkbox>
            <el-checkbox value="feishu">飞书机器人</el-checkbox>
          </el-checkbox-group>
        </el-form-item>
        <el-form-item v-if="form.channels.includes('email')" label="收件邮箱（逗号分隔多个）">
          <el-input v-model="form.emails" placeholder="reports@example.com" />
          <div class="tips">需先在「系统设置 → 邮件推送」配置 SMTP 服务器</div>
        </el-form-item>
        <el-form-item v-if="form.channels.includes('wecom')" label="企微机器人 Webhook">
          <el-input v-model="form.webhook" placeholder="https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=xxx" />
          <div class="tips">企微 Webhook 发 Markdown 摘要 + 每个图表组件一张图片（最多 6 张；不支持 Excel/PDF 文件附件，完整明细请走邮件或登录 MiniBI）</div>
        </el-form-item>
        <el-form-item v-if="form.channels.includes('dingtalk')" label="钉钉机器人">
          <el-input v-model="form.dingtalk_webhook" placeholder="https://oapi.dingtalk.com/robot/send?access_token=xxx" />
          <el-input v-model="form.dingtalk_secret" placeholder="加签密钥 SECxxx（未启用加签留空）" style="margin-top: 6px" />
          <div class="tips">群设置→机器人→添加自定义机器人获取 Webhook；若安全设置用「自定义关键词」，建议关键词填「日报」（摘要标题含此词）</div>
        </el-form-item>
        <el-form-item v-if="form.channels.includes('feishu')" label="飞书机器人">
          <el-input v-model="form.feishu_webhook" placeholder="https://open.feishu.cn/open-apis/bot/v2/hook/xxx" />
          <el-input v-model="form.feishu_secret" placeholder="签名校验密钥（未启用留空）" style="margin-top: 6px" />
          <div class="tips">群设置→群机器人→添加自定义机器人获取 Webhook；飞书以卡片消息发送摘要</div>
        </el-form-item>
        <el-form-item label="启用">
          <el-switch v-model="form.enabled" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dlg = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="save">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import api from '../api'
import AppIcon from '../components/AppIcon.vue'

const FORMAT_LABEL = { excel: 'Excel', pdf: 'PDF', png: '图片' }
const WEEK_LABELS = ['周一', '周二', '周三', '周四', '周五', '周六', '周日']

const list = ref([])
const dashboards = ref([])
const datasets = ref([])
const dlg = ref(false)
const saving = ref(false)
const runningId = ref(null)

const emptyForm = () => ({
  id: null,
  name: '',
  dashboard_id: null,
  formats: ['excel', 'pdf'],
  channels: ['email'],
  emails: '',
  webhook: '',
  dingtalk_webhook: '',
  dingtalk_secret: '',
  feishu_webhook: '',
  feishu_secret: '',
  schedule: { type: 'daily', time: '08:30', weekday: 0 },
  params: [],
  enabled: true,
})
const form = reactive(emptyForm())

// 含 SQL 参数的数据集 → 订阅里可配取值（支持动态日期 token）
const paramDefs = computed(() => {
  const out = []
  for (const ds of datasets.value) {
    for (const p of ds.sql_params || []) out.push({ ds, p })
  }
  return out
})

function paramEntry(dsId, name) {
  let e = form.params.find((x) => x.dataset_id === dsId && x.name === name)
  if (!e) {
    e = { dataset_id: dsId, name, value: '' }
    form.params.push(e)
  }
  return e
}

const dashName = (id) => dashboards.value.find((d) => d.id === id)?.name || `#${id}`

function scheduleLabel(s) {
  if (!s) return ''
  const t = s.time || '08:30'
  return s.type === 'weekly' ? `每${WEEK_LABELS[s.weekday || 0]} ${t}` : `每天 ${t}`
}

async function load() {
  list.value = await api.get('/subscriptions')
  dashboards.value = await api.get('/dashboards')
  try {
    datasets.value = await api.get('/datasets')
  } catch {
    datasets.value = []
  }
}

function openEdit(row) {
  Object.assign(form, emptyForm(), row ? JSON.parse(JSON.stringify(row)) : {})
  if (!form.schedule?.time) form.schedule = { type: 'daily', time: '08:30', weekday: 0 }
  if (!form.dashboard_id && dashboards.value.length) form.dashboard_id = dashboards.value[0].id
  dlg.value = true
}

async function save() {
  if (!form.name.trim()) return ElMessage.warning('请输入订阅名称')
  saving.value = true
  try {
    const body = {
      name: form.name,
      dashboard_id: form.dashboard_id,
      formats: form.formats,
      channels: form.channels,
      emails: form.emails,
      webhook: form.webhook,
      dingtalk_webhook: form.dingtalk_webhook,
      dingtalk_secret: form.dingtalk_secret,
      feishu_webhook: form.feishu_webhook,
      feishu_secret: form.feishu_secret,
      schedule: form.schedule,
      params: form.params,
      enabled: form.enabled,
    }
    if (form.id) await api.put(`/subscriptions/${form.id}`, body)
    else await api.post('/subscriptions', body)
    ElMessage.success('已保存')
    dlg.value = false
    await load()
  } catch {
    /* 拦截器已提示 */
  } finally {
    saving.value = false
  }
}

async function runNow(row) {
  runningId.value = row.id
  try {
    const res = await api.post(`/subscriptions/${row.id}/run`, {})
    ElMessage[res.status.startsWith('推送成功') ? 'success' : 'warning'](res.status)
    await load()
  } catch {
    /* 拦截器已提示 */
  } finally {
    runningId.value = null
  }
}

async function remove(row) {
  try {
    await ElMessageBox.confirm(`删除订阅「${row.name}」？`, '确认', { type: 'warning' })
    await api.delete(`/subscriptions/${row.id}`)
    ElMessage.success('已删除')
    await load()
  } catch {
    /* 取消 */
  }
}

onMounted(load)
</script>

<style scoped>
.subs-page { height: 100%; overflow: auto; }
.tips { font-size: var(--mb-fs-tiny); color: var(--mb-text-3); line-height: 1.6; }

/* 表格卡片化 */
.table-card {
  background: var(--mb-surface);
  border: 1px solid var(--mb-border);
  border-radius: var(--mb-r-lg);
  box-shadow: var(--mb-shadow-sm);
  padding: 8px;
  overflow: hidden;
  animation: mb-card-in 0.5s var(--mb-ease) 0.05s both;
  transition: box-shadow var(--mb-dur) var(--mb-ease), border-color var(--mb-dur) var(--mb-ease);
}
.table-card:hover { box-shadow: var(--mb-shadow-md); border-color: var(--mb-border-strong); }
.table-card :deep(.time-col) { color: var(--mb-text-3); }

.fmt-tags { display: flex; flex-wrap: wrap; gap: 4px; }
.chan-line { line-height: 1.7; }
.chan-ico { vertical-align: -2px; margin-right: 4px; color: var(--mb-text-3); }
.last-status { margin-left: 8px; }

.row-line { display: flex; gap: 8px; align-items: center; width: 100%; }
</style>
