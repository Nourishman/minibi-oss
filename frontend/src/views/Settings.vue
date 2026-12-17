<template>
  <div class="page settings-page">
    <div class="page-header">
      <div>
        <h2 class="page-title">{{ isAdmin() ? '系统设置' : '个人大模型配置' }}</h2>
        <div class="page-sub">
          {{ isAdmin() ? '配置大模型服务（任何 OpenAI 兼容 API）' : '可配置个人的大模型服务；不配置则使用系统默认（由管理员维护）' }}
        </div>
      </div>
    </div>

    <el-alert
      v-if="!isAdmin()"
      type="info"
      :closable="false"
      show-icon
      :title="personal ? '当前使用你的个人大模型配置' : '当前未配置个人大模型，使用系统默认配置'"
      class="set-alert"
    />

    <el-alert
      v-if="mock"
      type="warning"
      :closable="false"
      show-icon
      title="当前为模拟模式：未配置大模型 API Key，AI 功能将返回内置统计解读与规则化结果。"
      class="set-alert"
    />

    <div class="set-stack">
      <section class="set-card">
        <div class="set-head">
          <div class="group-title"><span class="set-ico"><AppIcon name="cpu" :size="16" /></span>大模型服务</div>
          <div class="set-desc">供应商、Base URL、API Key 与模型参数；密钥仅保存在服务端，界面不回显</div>
        </div>
        <el-form :model="form" label-width="110px">
          <el-form-item label="供应商名称">
            <el-input v-model="form.provider" placeholder="OpenAI 兼容" style="width: 320px" />
          </el-form-item>
          <el-form-item label="Base URL" required>
            <el-input v-model="form.base_url" placeholder="https://api.deepseek.com/v1" style="width: 520px" />
            <div class="tips">以 /v1 结尾的 OpenAI 兼容地址，例如：</div>
            <div class="tips">
              OpenAI：https://api.openai.com/v1 ｜ DeepSeek：https://api.deepseek.com/v1 ｜ 通义：https://dashscope.aliyuncs.com/compatible-mode/v1
            </div>
            <div class="tips">Kimi：https://api.moonshot.cn/v1 ｜ 文心 v2：https://qianfan.baidubce.com/v2</div>
          </el-form-item>
          <el-form-item label="API Key">
            <el-input
              v-model="form.api_key"
              type="password"
              show-password
              style="width: 520px"
              :placeholder="hasKey ? '已配置（留空表示不修改）' : 'sk-...'"
            />
          </el-form-item>
          <el-form-item label="模型" required>
            <el-input v-model="form.model" placeholder="gpt-4o-mini / deepseek-chat / qwen-plus ..." style="width: 320px" />
          </el-form-item>
          <el-form-item label="温度">
            <el-slider v-model="form.temperature" :min="0" :max="1" :step="0.1" style="width: 320px" />
          </el-form-item>
          <el-form-item class="set-actions set-actions--sticky">
            <el-button type="primary" :loading="saving" @click="save">保存配置</el-button>
            <el-button :loading="testing" @click="testConn">测试连接</el-button>
            <el-button v-if="hasKey" type="danger" plain @click="clearKey">{{ isAdmin() ? '清除 Key' : '恢复系统默认' }}</el-button>
          </el-form-item>
        </el-form>
        <el-divider />
        <div class="tips" style="margin-bottom: 8px">测试结果：</div>
        <el-alert v-if="testResult" :type="testResult.ok ? 'success' : 'error'" :title="testResult.message" :closable="false" show-icon />
      </section>

      <section v-if="isAdmin()" class="set-card">
        <div class="set-head">
          <div class="group-title"><span class="set-ico"><AppIcon name="palette" :size="16" /></span>外观与品牌</div>
          <div class="set-desc">项目名称 / 图标 / 皮肤模式，保存后立即生效</div>
        </div>
        <el-form label-width="110px">
          <el-form-item label="项目名称">
            <el-input v-model="brandForm.app_name" maxlength="30" show-word-limit style="width: 320px" placeholder="MiniBI" />
          </el-form-item>
          <el-form-item label="项目图标">
            <div style="display: flex; align-items: center; gap: 10px; width: 560px">
              <el-input v-model="brandForm.logo" clearable placeholder="留空使用默认图标；可粘贴图片 URL 或 data URL" />
              <el-upload :show-file-list="false" :auto-upload="false" accept="image/*" :on-change="onLogoFile">
                <el-button>上传图片</el-button>
              </el-upload>
              <img
                v-if="brandForm.logo"
                :src="brandForm.logo"
                style="width: 36px; height: 36px; object-fit: contain; border-radius: 8px; background: var(--mb-surface-3); border: 1px solid var(--mb-border); flex: none"
              />
              <AppIcon v-else name="chart-bar" :size="24" style="flex: none; color: var(--mb-text-3)" />
            </div>
            <div class="tips">保存后显示在侧边栏与浏览器标签页，支持 300KB 以内的图片</div>
          </el-form-item>
          <el-form-item label="皮肤模式">
            <el-radio-group v-model="brandForm.theme">
              <el-radio-button value="light"><AppIcon name="sun" :size="13" class="theme-ico" />亮色</el-radio-button>
              <el-radio-button value="dark"><AppIcon name="moon" :size="13" class="theme-ico" />暗色</el-radio-button>
              <el-radio-button value="auto"><AppIcon name="monitor" :size="13" class="theme-ico" />跟随系统</el-radio-button>
            </el-radio-group>
            <div class="tips" style="width: 100%; margin-top: 4px">跟随系统：自动匹配操作系统的深浅色偏好，图表配色同步切换</div>
          </el-form-item>
          <el-form-item class="set-actions">
            <el-button type="primary" :loading="brandSaving" @click="saveBrandAll">保存外观</el-button>
            <el-button @click="resetBrand">恢复默认</el-button>
          </el-form-item>
        </el-form>
      </section>

      <section class="set-card">
        <div class="set-head">
          <div class="group-title"><span class="set-ico"><AppIcon name="contrast" :size="16" /></span>皮肤模式</div>
          <div class="set-desc">个人偏好：不设置则跟随管理员设置的全局皮肤</div>
        </div>
        <el-radio-group v-model="uiTheme" @change="pickTheme">
          <el-radio-button value="">跟随全局</el-radio-button>
          <el-radio-button value="light"><AppIcon name="sun" :size="13" class="theme-ico" />亮色</el-radio-button>
          <el-radio-button value="dark"><AppIcon name="moon" :size="13" class="theme-ico" />暗色</el-radio-button>
          <el-radio-button value="auto"><AppIcon name="monitor" :size="13" class="theme-ico" />跟随系统</el-radio-button>
        </el-radio-group>
        <div class="tips" style="margin-top: 10px">跟随系统：自动匹配操作系统的深浅色偏好；切换立即生效，仅对自己生效</div>
      </section>

      <section class="set-card">
        <div class="set-head">
          <div class="group-title"><span class="set-ico"><AppIcon name="palette" :size="16" /></span>背景颜色</div>
          <div class="set-desc">个人偏好：切换主界面背景色，仅对自己生效；浅色适合亮色模式、深色适合暗色模式，可随时恢复默认</div>
        </div>
        <div class="bg-swatches">
          <div
            v-for="c in BG_COLORS"
            :key="c.label"
            class="bg-swatch"
            :class="{ active: uiColor === c.value }"
            :style="{ background: c.value || 'var(--mb-surface-3)' }"
            @click="pickBg(c)"
          >
            <span>{{ c.label }}</span>
          </div>
        </div>
      </section>

      <section v-if="isAdmin()" class="set-card">
        <div class="set-head">
          <div class="group-title"><span class="set-ico"><AppIcon name="link" :size="16" /></span>集成登录（iframe 免登）</div>
          <div class="set-desc">第三方系统嵌入 MiniBI 时按当前登录人自动登录，互不影响</div>
        </div>
        <div style="display: flex; gap: 8px; align-items: center; margin-bottom: 12px">
          <el-button @click="copySecret">复制集成密钥</el-button>
          <el-button @click="genSecret">重新生成密钥</el-button>
        </div>
        <div class="tips">
          在第三方服务端用集成密钥对「用户名|Unix 时间戳（秒）」的 UTF-8 字节计算 HMAC-SHA256，
          将签名转为小写十六进制。链接在 5 分钟内有效。请勿将密钥写入浏览器代码或链接。
        </div>
        <pre class="sso-snippet">{{ ssoSnippet }}</pre>
        <div class="tips">用户名需经 URL 编码。首次登录会自动创建普通用户。管理员需用密码登录。</div>
      </section>

      <section v-if="isAdmin()" class="set-card">
        <div class="set-head">
          <div class="group-title"><span class="set-ico"><AppIcon name="menu" :size="16" /></span>侧边栏菜单</div>
          <div class="set-desc">点击左侧图标可更换内置 SVG 图标，右侧改名；留空即为默认，保存后立即生效</div>
        </div>
        <div v-for="m in menuForm.items" :key="m.key" class="row-line" style="margin-bottom: 8px">
          <el-popover placement="bottom-start" :width="330" trigger="click">
            <template #reference>
              <button class="icon-pick-btn" :title="`更换「${m.dlabel}」菜单图标`" type="button">
                <AppIcon v-if="!m.icon || isIconName(m.icon)" :name="m.icon || m.key" :size="17" />
                <span v-else class="icon-pick-char">{{ m.icon }}</span>
                <span class="icon-pick-label">{{ m.dlabel }}</span>
                <AppIcon name="edit" :size="12" class="icon-pick-edit" />
              </button>
            </template>
            <div class="icon-picker">
              <div class="ip-head">
                <span>选择「{{ m.dlabel }}」图标</span>
                <el-button link size="small" type="primary" @click="m.icon = ''">恢复内置</el-button>
              </div>
              <div v-for="g in ICON_GROUPS" :key="g.title" class="ip-group">
                <div class="ip-group-title">{{ g.title }}</div>
                <div class="ip-grid">
                  <button
                    v-for="n in g.icons"
                    :key="n"
                    type="button"
                    class="ip-cell"
                    :class="{ active: m.icon === n }"
                    :title="n"
                    @click="m.icon = n"
                  >
                    <AppIcon :name="n" :size="16" />
                  </button>
                </div>
              </div>
              <el-input v-model="m.icon" placeholder="或输入单个字符图标（如 emoji）" maxlength="4" clearable size="small" />
            </div>
          </el-popover>
          <el-input v-model="m.label" :placeholder="`默认 ${m.dlabel}`" style="flex: 1" maxlength="20" clearable />
        </div>
        <el-form label-position="top" style="margin-top: 10px">
          <el-form-item label="侧边栏底部文字（留空使用默认）">
            <el-input v-model="menuForm.footer" placeholder="轻量级智能 BI 平台" maxlength="30" style="width: 360px" />
          </el-form-item>
          <el-form-item class="set-actions">
            <el-button type="primary" :loading="menuSaving" @click="saveMenus">保存菜单设置</el-button>
            <el-button @click="resetMenus">恢复默认</el-button>
          </el-form-item>
        </el-form>
      </section>

      <section v-if="isAdmin()" class="set-card">
        <div class="set-head">
          <div class="group-title"><span class="set-ico"><AppIcon name="mail" :size="16" /></span>邮件推送（SMTP）</div>
          <div class="set-desc">订阅推送发邮件所用；密码加密存储，仅本人配置</div>
        </div>
        <el-form label-width="70px">
          <el-form-item label="服务器">
            <div style="display: flex; gap: 8px; align-items: center; width: 100%">
              <el-input v-model="smtpForm.host" placeholder="smtp.qq.com" style="flex: 1" />
              <el-input-number v-model="smtpForm.port" :min="1" :max="65535" :controls="false" style="width: 90px" />
              <el-checkbox v-model="smtpForm.ssl">SSL</el-checkbox>
            </div>
          </el-form-item>
          <el-form-item label="账号密码">
            <div style="display: flex; gap: 8px; width: 100%">
              <el-input v-model="smtpForm.user" placeholder="账号：发信邮箱地址" style="flex: 1" />
              <el-input
                v-model="smtpForm.password"
                type="password"
                show-password
                :placeholder="smtpForm.has_password ? '密码：已配置（留空不修改）' : '密码：QQ/163 填授权码'"
                style="flex: 1"
              />
              <el-input v-model="smtpForm.sender" placeholder="发件人（留空=账号）" style="flex: 1" />
            </div>
            <div class="tips" style="width: 100%">QQ/163 密码栏填授权码，企业邮箱填密码；发件人留空默认用账号</div>
          </el-form-item>
          <el-form-item class="set-actions">
            <el-button type="primary" :loading="smtpSaving" @click="saveSmtp">保存邮件配置</el-button>
          </el-form-item>
        </el-form>
      </section>

      <section v-if="isAdmin()" class="set-card">
        <div class="set-head">
          <div class="group-title"><span class="set-ico"><AppIcon name="shield" :size="16" /></span>水印</div>
          <div class="set-desc">开启后全站页面、打印及导出的 Excel/PDF/图片均带半透明水印</div>
        </div>
        <el-form label-width="70px">
          <el-form-item label="启用">
            <el-switch v-model="wmForm.enabled" />
          </el-form-item>
          <el-form-item label="水印内容">
            <div style="display: flex; gap: 8px; width: 100%">
              <el-input v-model="wmForm.text" placeholder="如：{user} · {date} · 内部资料" maxlength="60" style="flex: 1" />
              <el-input-number v-model="wmForm.opacity" :min="0.02" :max="0.2" :step="0.01" :controls="false" style="width: 90px" title="透明度" />
            </div>
            <div class="tips" style="width: 100%">支持动态 token：{user}=查看人用户名、{date}=日期、{datetime}=日期时间；右侧为透明度</div>
          </el-form-item>
          <el-form-item class="set-actions">
            <el-button type="primary" :loading="wmSaving" @click="saveWm">保存水印配置</el-button>
          </el-form-item>
        </el-form>
      </section>

      <section v-if="isAdmin()" class="set-card">
        <div class="set-head">
          <div class="group-title"><span class="set-ico"><AppIcon name="clock" :size="16" /></span>每日作业</div>
          <div class="set-desc">每天到点自动执行：追加指标历史（环比/趋势回看）；可选预热 T+1 快照</div>
        </div>
        <el-form label-width="100px">
          <el-form-item label="执行时间">
            <el-time-picker v-model="djForm.time" format="HH:mm" value-format="HH:mm" style="width: 130px" />
          </el-form-item>
          <el-form-item label="T+1 预热">
            <el-switch v-model="djForm.preheat" />
            <span class="tips" style="margin-left: 8px">到点主动生成「离线 T+1」数据集的当日快照，白天查看不依赖首次访问、源库夜间抖动不影响</span>
          </el-form-item>
          <el-form-item label="报表范围">
            <el-select v-model="djForm.dashboard_ids" multiple collapse-tags placeholder="留空 = 全部报表" style="width: 340px">
              <el-option v-for="d in dashList" :key="d.id" :value="d.id" :label="d.name" />
            </el-select>
          </el-form-item>
          <el-form-item class="set-actions">
            <el-button type="primary" :loading="djSaving" @click="saveDj">保存每日作业</el-button>
            <el-button :loading="djRunning" @click="runDjNow">立即快照</el-button>
          </el-form-item>
        </el-form>
      </section>

      <section v-if="isAdmin()" class="set-card">
        <div class="set-head">
          <div class="group-title"><span class="set-ico"><AppIcon name="robot" :size="16" /></span>AI 助手文案</div>
          <div class="set-desc">自定义 AI 助手页的欢迎语与快捷提问，保存后立即生效</div>
        </div>
        <el-form label-position="top">
          <el-form-item label="欢迎语（支持 Markdown，留空使用默认文案）">
            <el-input v-model="aiTextForm.welcome" type="textarea" :rows="10" />
          </el-form-item>
          <el-form-item label="快捷提问（每行一条，留空使用默认文案）">
            <el-input
              v-model="aiTextForm.quickText"
              type="textarea"
              :rows="6"
              placeholder="这个系统有哪些功能？&#10;怎么配置大模型 API？"
            />
          </el-form-item>
          <el-form-item class="set-actions">
            <el-button type="primary" :loading="aiTextSaving" @click="saveAiTexts">保存 AI 文案</el-button>
            <el-button @click="resetAiTexts">恢复默认文案</el-button>
          </el-form-item>
        </el-form>
      </section>

      <section v-if="isAdmin()" class="set-card">
        <div class="set-head">
          <div class="group-title"><span class="set-ico"><AppIcon name="plug" :size="16" /></span>AI 工具与 MCP</div>
          <div class="set-desc">给 AI 助手接入数据库查询与外部工具（需已配置大模型）</div>
        </div>

        <el-form label-width="140px">
          <el-form-item label="数据库查询工具">
            <el-switch v-model="aiForm.db_tool_enabled" />
            <div class="tips" style="width: 100%">
              开启后 AI 可对已授权的数据源执行<b>只读查询</b>（列表结构 / 样例 / SELECT），自动查数回答问题
            </div>
          </el-form-item>
          <el-form-item v-if="aiForm.db_tool_enabled" label="授权数据源">
            <el-select v-model="aiForm.db_tool_datasources" multiple collapse-tags style="width: 100%" placeholder="不选 = 允许全部数据源">
              <el-option v-for="d in datasourceOptions" :key="d.id" :value="d.id" :label="`${d.name}（${d.db_type}）`" />
            </el-select>
            <div class="tips">留空表示 AI 可查询全部数据源；查询均为只读（仅 SELECT / WITH）</div>
          </el-form-item>
          <el-form-item label="工具调用轮次">
            <el-input-number v-model="aiForm.max_tool_rounds" :min="1" :max="12" style="width: 160px" />
            <div class="tips" style="width: 100%">单次提问中 AI 最多连续调用工具的轮数</div>
          </el-form-item>

          <el-divider content-position="left">MCP 服务器（Model Context Protocol）</el-divider>
          <el-table :data="aiForm.mcp_servers" size="small" border style="width: 100%">
            <el-table-column prop="name" label="名称" width="140" />
            <el-table-column label="传输" width="80">
              <template #default="{ row }">{{ row.transport === 'http' ? 'HTTP' : 'stdio' }}</template>
            </el-table-column>
            <el-table-column label="目标" min-width="220">
              <template #default="{ row }">
                <span class="mono">{{ row.transport === 'http' ? row.url : row.command + ' ' + (row.args || '') }}</span>
              </template>
            </el-table-column>
            <el-table-column label="启用" width="70">
              <template #default="{ row }">
                <el-switch v-model="row.enabled" size="small" />
              </template>
            </el-table-column>
            <el-table-column label="操作" width="130">
              <template #default="{ row }">
                <el-button size="small" link type="primary" @click="editMcp(row)">编辑</el-button>
                <el-button size="small" link type="danger" @click="removeMcp(row)">删除</el-button>
              </template>
            </el-table-column>
          </el-table>
          <div class="ai-ops">
            <el-button size="small" @click="addMcp">＋ 添加 MCP 服务器</el-button>
            <el-button type="primary" :loading="aiSaving" @click="saveAiConfig">保存 AI 工具配置</el-button>
          </div>
          <div class="tips" style="margin-top: 8px">
            MCP 服务器把外部工具接入 AI 助手：stdio = 本机命令启动（如 python / npx 脚本），HTTP = 远程 Streamable HTTP 服务。
            仅连接可信服务。
          </div>
        </el-form>
      </section>
    </div>

    <el-dialog v-model="mcpDlg" :title="mcpForm.index >= 0 ? '编辑 MCP 服务器' : '添加 MCP 服务器'" width="640px">
      <el-form label-width="110px">
        <el-form-item label="名称" required>
          <el-input v-model="mcpForm.name" maxlength="40" placeholder="如：数据分析服务" />
        </el-form-item>
        <el-form-item label="传输方式">
          <el-radio-group v-model="mcpForm.transport">
            <el-radio-button value="stdio">stdio（本机命令）</el-radio-button>
            <el-radio-button value="http">HTTP（远程）</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <template v-if="mcpForm.transport === 'stdio'">
          <el-form-item label="启动命令" required>
            <el-input v-model="mcpForm.command" placeholder="python / npx / node ..." />
          </el-form-item>
          <el-form-item label="参数">
            <el-input v-model="mcpForm.args" placeholder="多个参数用空格分隔" />
          </el-form-item>
          <el-form-item label="环境变量">
            <el-input v-model="mcpForm.env" type="textarea" :rows="3" placeholder="每行一个 KEY=VALUE（可选）" />
          </el-form-item>
        </template>
        <template v-else>
          <el-form-item label="服务地址" required>
            <el-input v-model="mcpForm.url" placeholder="http://host:port/mcp" />
          </el-form-item>
          <el-form-item label="请求头">
            <el-input v-model="mcpForm.headers" type="textarea" :rows="3" placeholder="每行一个 KEY: VALUE（可选）" />
          </el-form-item>
        </template>
        <el-form-item label="启用">
          <el-switch v-model="mcpForm.enabled" />
        </el-form-item>
      </el-form>
      <div v-if="mcpTest" style="margin-bottom: 10px">
        <el-alert :type="mcpTest.ok ? 'success' : 'error'" :closable="false" show-icon>
          <template #title>{{ mcpTest.ok ? `连接成功，发现 ${mcpTest.tools.length} 个工具` : '连接失败' }}</template>
          <div v-if="mcpTest.tools.length">
            <div v-for="t in mcpTest.tools" :key="t.name" class="mono">• {{ t.name }}：{{ t.description }}</div>
          </div>
          <div v-if="mcpTest.errors && mcpTest.errors.length" class="mono">{{ mcpTest.errors.join('；') }}</div>
        </el-alert>
      </div>
      <template #footer>
        <el-button :loading="mcpTesting" @click="testMcp">测试连接</el-button>
        <el-button @click="mcpDlg = false">取消</el-button>
        <el-button type="primary" @click="saveMcp">确定</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import api from '../api'
import AppIcon from '../components/AppIcon.vue'
import { ICON_GROUPS, isIconName } from '../utils/iconNames'
import { applyUiPrefs, brand, loadBrand, saveBrand, setPersonalTheme } from '../store/theme'
import { DEFAULT_MENUS } from '../utils/menuMeta'
import { isAdmin, user } from '../store/user'

const form = reactive({ provider: 'OpenAI 兼容', base_url: '', api_key: '', model: 'gpt-4o-mini', temperature: 0.3 })
const mock = ref(true)
const hasKey = ref(false)
const personal = ref(false)
const saving = ref(false)
const testing = ref(false)
const testResult = ref(null)

const brandForm = reactive({ app_name: 'MiniBI', logo: '', theme: 'light' })
const brandSaving = ref(false)

// —— AI 工具与 MCP ——
const aiForm = reactive({ db_tool_enabled: true, db_tool_datasources: [], max_tool_rounds: 6, mcp_servers: [] })
const datasourceOptions = ref([])
const aiSaving = ref(false)
const mcpDlg = ref(false)
const mcpForm = reactive({ index: -1, name: '', transport: 'stdio', command: '', args: '', env: '', url: '', headers: '', enabled: true })
const mcpTesting = ref(false)
const mcpTest = ref(null)

async function loadAi() {
  try {
    const cfg = await api.get('/ai/config')
    aiForm.db_tool_enabled = cfg.db_tool_enabled
    aiForm.db_tool_datasources = cfg.db_tool_datasources || []
    aiForm.max_tool_rounds = cfg.max_tool_rounds
    aiForm.mcp_servers = cfg.mcp_servers || []
  } catch {
    /* 忽略 */
  }
  try {
    datasourceOptions.value = await api.get('/datasources')
  } catch {
    datasourceOptions.value = []
  }
}

async function saveAiConfig() {
  aiSaving.value = true
  try {
    await api.put('/ai/config', { ...aiForm })
    ElMessage.success('AI 工具配置已保存，下一条提问即生效')
  } catch {
    /* 拦截器已提示 */
  } finally {
    aiSaving.value = false
  }
}

function addMcp() {
  Object.assign(mcpForm, { index: -1, name: '', transport: 'stdio', command: '', args: '', env: '', url: '', headers: '', enabled: true })
  mcpTest.value = null
  mcpDlg.value = true
}

function editMcp(row) {
  const idx = aiForm.mcp_servers.indexOf(row)
  Object.assign(mcpForm, { ...row, index: idx })
  mcpTest.value = null
  mcpDlg.value = true
}

function removeMcp(row) {
  aiForm.mcp_servers = aiForm.mcp_servers.filter((x) => x !== row)
}

async function testMcp() {
  mcpTesting.value = true
  mcpTest.value = null
  try {
    mcpTest.value = await api.post('/ai/mcp/test', { ...mcpForm, index: undefined })
  } catch {
    mcpTest.value = { ok: false, tools: [], errors: ['请求失败，请检查命令/地址是否正确'] }
  } finally {
    mcpTesting.value = false
  }
}

function saveMcp() {
  if (!mcpForm.name.trim()) return ElMessage.warning('请填写名称')
  if (mcpForm.transport === 'stdio' && !mcpForm.command.trim()) return ElMessage.warning('请填写启动命令')
  if (mcpForm.transport === 'http' && !mcpForm.url.trim()) return ElMessage.warning('请填写服务地址')
  const item = { ...mcpForm }
  delete item.index
  if (mcpForm.index >= 0) aiForm.mcp_servers.splice(mcpForm.index, 1, item)
  else aiForm.mcp_servers.push(item)
  mcpDlg.value = false
}

// —— 集成登录密钥（iframe 免登） ——
const ssoSnippet = window.location.origin + '/#/view/1?sso_user=<用户名>&sso_ts=<时间戳>&sso_sign=<签名>'

async function genSecret() {
  try {
    await ElMessageBox.confirm('现有集成密钥将立即失效，确定重新生成吗？', '重新生成密钥')
  } catch {
    return
  }
  await api.post('/auth/sso-secret/regenerate')
  ElMessage.success('已生成新密钥，请复制到集成方服务端')
}

async function copySecret() {
  const { secret } = await api.get('/auth/sso-secret')
  try {
    await navigator.clipboard.writeText(secret)
    ElMessage.success('已复制，请妥善保管')
  } catch {
    ElMessage.error('无法复制，请在 HTTPS 或本机环境下允许剪贴板访问')
  }
}

// —— 皮肤模式（个人偏好，空 = 跟随全局） ——
const uiTheme = ref('')

async function pickTheme(t) {
  const u = await api.put('/auth/ui-prefs', { theme: t })
  user.ui_prefs = u.ui_prefs
  uiTheme.value = u.ui_prefs.theme || ''
  setPersonalTheme(uiTheme.value)
  ElMessage.success('皮肤模式已更新')
}

// —— 背景颜色（个人偏好）：亮暗模式下都直接作为页面背景 ——
const BG_COLORS = [
  { label: '默认', value: '' },
  { label: '浅蓝', value: '#e8f1fb' },
  { label: '浅绿', value: '#e7f6ec' },
  { label: '浅紫', value: '#f1ecfa' },
  { label: '浅橙', value: '#fdf1e6' },
  { label: '浅粉', value: '#fdeef2' },
  { label: '深蓝', value: '#1a2332' },
  { label: '深青', value: '#14262b' },
  { label: '深紫', value: '#241b32' },
]
const uiColor = ref('')

async function pickBg(c) {
  const u = await api.put('/auth/ui-prefs', { bg_color: c.value })
  user.ui_prefs = u.ui_prefs
  uiColor.value = c.value
  applyUiPrefs(user.ui_prefs)
  ElMessage.success('背景颜色已更新')
}

// —— 侧边栏菜单自定义 ——
const menuForm = reactive({
  items: DEFAULT_MENUS.map((m) => ({ key: m.key, icon: '', label: '', dicon: m.icon, dlabel: m.label })),
  footer: '',
})
const menuSaving = ref(false)

function syncMenuForm() {
  for (const it of menuForm.items) {
    const c = (brand.menu_items || []).find((x) => x.key === it.key)
    it.icon = c?.icon || ''
    it.label = c?.label || ''
  }
  menuForm.footer = brand.aside_footer || ''
}

async function saveMenus() {
  menuSaving.value = true
  try {
    await api.put('/system/settings', {
      menu_items: menuForm.items.filter((x) => x.icon || x.label),
      aside_footer: menuForm.footer,
    })
    await loadBrand(true)
    ElMessage.success('已保存，侧边栏即时生效')
  } catch {
    /* 拦截器已提示 */
  } finally {
    menuSaving.value = false
  }
}

async function resetMenus() {
  menuForm.items.forEach((x) => {
    x.icon = ''
    x.label = ''
  })
  menuForm.footer = ''
  await saveMenus()
}

// —— AI 助手文案（欢迎语 + 快捷提问） ——
const aiTextForm = reactive({ welcome: '', quickText: '' })
const aiTextSaving = ref(false)

function syncAiTextForm() {
  aiTextForm.welcome = brand.welcome || ''
  aiTextForm.quickText = (brand.quick_asks || []).join('\n')
}

async function saveAiTexts() {
  aiTextSaving.value = true
  try {
    await api.put('/system/settings', {
      welcome: aiTextForm.welcome,
      quick_asks: aiTextForm.quickText.split('\n').map((s) => s.trim()).filter(Boolean),
    })
    await loadBrand(true)
    ElMessage.success('已保存，AI 助手页面即时生效')
  } catch {
    /* 拦截器已提示 */
  } finally {
    aiTextSaving.value = false
  }
}

async function resetAiTexts() {
  aiTextForm.welcome = ''
  aiTextForm.quickText = ''
  await saveAiTexts()
}

function syncBrandForm() {
  brandForm.app_name = brand.app_name
  brandForm.logo = brand.logo || ''
  brandForm.theme = brand.theme || 'light'
}

async function saveBrandAll() {
  brandSaving.value = true
  try {
    await saveBrand({ app_name: brandForm.app_name, logo: brandForm.logo, theme: brandForm.theme })
    ElMessage.success('外观已保存并生效')
  } catch {
    /* 拦截器已提示 */
  } finally {
    brandSaving.value = false
  }
}

async function resetBrand() {
  brandForm.app_name = 'MiniBI'
  brandForm.logo = ''
  brandForm.theme = 'light'
  await saveBrandAll()
}

function onLogoFile(file) {
  if (file.size > 300 * 1024) {
    ElMessage.warning('图标请使用 300KB 以内的图片')
    return
  }
  const reader = new FileReader()
  reader.onload = () => {
    brandForm.logo = reader.result
    saveBrandAll()
  }
  reader.readAsDataURL(file.raw)
}

async function load() {
  const s = await api.get('/llm/settings')
  mock.value = s.mock_mode
  hasKey.value = s.has_key
  personal.value = !!s.personal
  form.provider = s.provider || 'OpenAI 兼容'
  form.base_url = s.base_url || ''
  form.model = s.model || 'gpt-4o-mini'
  form.temperature = s.temperature ?? 0.3
}

async function save() {
  saving.value = true
  try {
    const res = await api.put('/llm/settings', {
      provider: form.provider,
      base_url: form.base_url,
      api_key: form.api_key || null,
      model: form.model,
      temperature: form.temperature,
    })
    mock.value = res.mock_mode
    ElMessage.success(res.mock_mode ? '已保存（仍未配置 API Key，处于模拟模式）' : '保存成功，AI 功能已启用')
    form.api_key = ''
    load()
  } catch {
    /* 拦截器已提示 */
  } finally {
    saving.value = false
  }
}

async function testConn() {
  testing.value = true
  testResult.value = null
  try {
    testResult.value = await api.post('/llm/settings/test')
  } catch {
    testResult.value = { ok: false, message: '测试请求失败' }
  } finally {
    testing.value = false
  }
}

async function clearKey() {
  await api.put('/llm/settings', {
    provider: form.provider,
    base_url: form.base_url,
    clear_key: true,
    model: form.model,
    temperature: form.temperature,
  })
  ElMessage.success('已清除 API Key，回到模拟模式')
  load()
}

watch(brand, syncBrandForm, { immediate: true, deep: true })

// —— 水印配置（全站 + 导出附件） ——
const wmForm = reactive({ enabled: false, text: '', opacity: 0.06 })
const wmSaving = ref(false)

watch(
  brand,
  () => {
    const w = brand.watermark || {}
    wmForm.enabled = !!w.enabled
    wmForm.text = w.text || ''
    wmForm.opacity = Number(w.opacity) || 0.06
  },
  { immediate: true, deep: true },
)

async function saveWm() {
  wmSaving.value = true
  try {
    await api.put('/system/settings', { watermark: { enabled: wmForm.enabled, text: wmForm.text, opacity: wmForm.opacity } })
    await loadBrand(true)
    ElMessage.success('水印配置已保存，全站即时生效')
  } catch {
    /* 拦截器已提示 */
  } finally {
    wmSaving.value = false
  }
}

// —— 每日作业：指标历史追加 + T+1 预热 ——
const djForm = reactive({ time: '06:30', preheat: false, dashboard_ids: [] })
const djSaving = ref(false)
const djRunning = ref(false)
const dashList = ref([])

watch(
  brand,
  () => {
    const dj = brand.daily_job || {}
    djForm.time = dj.time || '06:30'
    djForm.preheat = !!dj.preheat
    djForm.dashboard_ids = [...(dj.dashboard_ids || [])]
  },
  { immediate: true, deep: true },
)

async function saveDj() {
  djSaving.value = true
  try {
    await api.put('/system/settings', { daily_job: { time: djForm.time, preheat: djForm.preheat, dashboard_ids: djForm.dashboard_ids } })
    await loadBrand(true)
    ElMessage.success('每日作业配置已保存')
  } catch {
    /* 拦截器已提示 */
  } finally {
    djSaving.value = false
  }
}

async function runDjNow() {
  djRunning.value = true
  try {
    const r = await api.post('/system/snapshot-now', {})
    ElMessage.success(`已执行：指标快照 ${r.snapshots} 个${r.preheated ? `，预热快照 ${r.preheated} 个` : ''}`)
  } catch {
    /* 拦截器已提示 */
  } finally {
    djRunning.value = false
  }
}

// —— 邮件推送 SMTP（订阅推送发邮件所用；密码加密存储） ——
const smtpForm = reactive({ host: '', port: 465, ssl: true, user: '', sender: '', password: '', has_password: false })
const smtpSaving = ref(false)

async function loadSmtp() {
  try {
    const s = await api.get('/system/smtp')
    Object.assign(smtpForm, { ...s, password: '' })
  } catch {
    /* 非 admin 或接口失败忽略 */
  }
}

async function saveSmtp() {
  smtpSaving.value = true
  try {
    await api.put('/system/smtp', {
      host: smtpForm.host,
      port: smtpForm.port,
      ssl: smtpForm.ssl,
      user: smtpForm.user,
      sender: smtpForm.sender,
      password: smtpForm.password,
    })
    smtpForm.password = ''
    smtpForm.has_password = true
    ElMessage.success('邮件配置已保存')
  } catch {
    /* 拦截器已提示 */
  } finally {
    smtpSaving.value = false
  }
}

onMounted(async () => {
  await loadBrand() // 确保拿到管理员自定义的 AI 文案与菜单
  syncAiTextForm()
  syncMenuForm()
  uiColor.value = user.ui_prefs?.bg_color || ''
  uiTheme.value = user.ui_prefs?.theme || ''
  load()
  if (isAdmin()) loadAi()
  if (isAdmin()) loadSmtp()
  if (isAdmin()) {
    api
      .get('/dashboards')
      .then((l) => (dashList.value = l))
      .catch(() => {})
  }
})
</script>

<style scoped>
.settings-page { max-width: 860px; }

/* 分组卡片栈：级联入场 */
.set-stack { display: flex; flex-direction: column; gap: 20px; }
.set-stack > * { animation: mb-set-in 0.5s var(--mb-ease) both; }
.set-stack > *:nth-child(1) { animation-delay: 0.03s; }
.set-stack > *:nth-child(2) { animation-delay: 0.08s; }
.set-stack > *:nth-child(3) { animation-delay: 0.13s; }
.set-stack > *:nth-child(4) { animation-delay: 0.18s; }
.set-stack > *:nth-child(5) { animation-delay: 0.23s; }
.set-stack > *:nth-child(6) { animation-delay: 0.28s; }
.set-stack > *:nth-child(n+7) { animation-delay: 0.33s; }
@keyframes mb-set-in {
  from { opacity: 0; transform: translateY(14px) scale(0.985); }
  to { opacity: 1; transform: none; }
}

.set-alert { margin-bottom: 16px; animation: mb-set-in 0.45s var(--mb-ease) both; }

/* 设置分组卡片 */
.set-card {
  background: var(--mb-surface);
  border: 1px solid var(--mb-border);
  border-radius: var(--mb-r-md);
  box-shadow: var(--mb-shadow-sm);
  padding: 24px 28px 26px;
  transition: box-shadow var(--mb-dur) var(--mb-ease), border-color var(--mb-dur) var(--mb-ease);
}
.set-card:hover { box-shadow: var(--mb-shadow-md); border-color: var(--mb-border-strong); }

.set-head { margin-bottom: 20px; }
.group-title {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: var(--mb-fs-title);
  font-weight: 650;
  letter-spacing: -0.01em;
  color: var(--mb-text);
}
.set-ico {
  width: 32px;
  height: 32px;
  flex: none;
  display: grid;
  place-items: center;
  font-size: 16px;
  border-radius: 10px;
  background: linear-gradient(135deg, var(--mb-primary-soft), var(--mb-primary-softer));
  box-shadow: inset 0 0 0 1px var(--mb-border);
  color: var(--mb-primary);
}
.theme-ico { vertical-align: -2px; margin-right: 4px; }
.set-desc { margin: 8px 0 0 42px; font-size: var(--mb-fs-small); color: var(--mb-text-3); line-height: 1.6; }

/* 通用辅助 */
.tips { color: var(--mb-text-3); font-size: var(--mb-fs-tiny); line-height: 1.7; }
.tips b { color: var(--mb-text-2); font-weight: 600; }
.mono { font-family: Consolas, Monaco, monospace; font-size: var(--mb-fs-tiny); }
.row-line { display: flex; align-items: center; gap: 10px; }
.row-line .el-tag { flex: none; }

/* 分组底部操作区 */
.set-card .el-form-item.set-actions {
  margin-top: 4px;
  margin-bottom: 0;
  padding-top: 20px;
  border-top: 1px solid var(--mb-border);
}
/* 主配置：吸底 + 渐变遮罩 */
.set-card .el-form-item.set-actions--sticky {
  position: sticky;
  bottom: 0;
  z-index: 5;
  margin: 8px -28px -28px;
  padding: 30px 28px 18px;
  border-top: none;
  background: linear-gradient(180deg, color-mix(in srgb, var(--mb-surface) 0%, transparent) 0%, var(--mb-surface) 45%);
  border-radius: 0 0 var(--mb-r-md) var(--mb-r-md);
}
.ai-ops {
  margin-top: 14px;
  padding-top: 18px;
  border-top: 1px solid var(--mb-border);
  display: flex;
  gap: 10px;
}

/* SSO 代码片段：深色代码块 */
.sso-snippet {
  margin: 2px 0 4px;
  background: #191e2b;
  border: 1px solid rgba(255, 255, 255, 0.06);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.04);
  color: #c8d0e0;
  padding: 14px 16px;
  border-radius: var(--mb-r-sm);
  font-family: Consolas, Monaco, monospace;
  font-size: var(--mb-fs-tiny);
  line-height: 1.7;
  overflow: auto;
  white-space: pre;
}

/* 背景色板 */
.bg-swatches { display: flex; flex-wrap: wrap; gap: 14px; }
.bg-swatch {
  position: relative;
  width: 96px;
  height: 64px;
  border-radius: var(--mb-r-sm);
  border: 2px solid var(--mb-border-strong);
  overflow: hidden;
  display: flex;
  align-items: flex-end;
  cursor: pointer;
  transition:
    border-color var(--mb-dur-fast) var(--mb-ease),
    box-shadow var(--mb-dur-fast) var(--mb-ease),
    transform var(--mb-dur-fast) var(--mb-ease);
}
.bg-swatch span {
  width: 100%;
  padding: 3px 0 4px;
  text-align: center;
  font-size: var(--mb-fs-tiny);
  color: var(--mb-text-2);
  background: var(--mb-surface);
  border-top: 1px solid var(--mb-border);
  transition: color var(--mb-dur-fast) var(--mb-ease);
}
.bg-swatch:hover {
  border-color: var(--mb-primary-hover);
  transform: translateY(-2px);
  box-shadow: var(--mb-shadow-md);
}
.bg-swatch.active { border-color: var(--mb-primary); box-shadow: 0 0 0 3px var(--mb-primary-soft); }
.bg-swatch.active span { color: var(--mb-primary); font-weight: 600; }
.bg-swatch.active::after {
  content: '✓';
  position: absolute;
  top: 5px;
  right: 5px;
  width: 18px;
  height: 18px;
  border-radius: 50%;
  background: linear-gradient(135deg, var(--iris-500), var(--iris-600));
  color: #fff;
  font-size: 11px;
  line-height: 18px;
  text-align: center;
  box-shadow: 0 2px 8px rgba(91, 76, 228, 0.45);
}
</style>
