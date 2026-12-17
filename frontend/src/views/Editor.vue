<template>
  <div class="editor-page">
    <div class="ed-toolbar">
      <el-button @click="$router.push('/dashboards')"><AppIcon name="back" :size="15" class="btn-ico" />返回</el-button>
      <span class="ed-divider"></span>
      <el-input v-model="dash.name" style="width: 200px" placeholder="报表名称" />
      <el-input v-model="dash.description" style="width: 260px" placeholder="报表描述（展示在报表中心卡片）" />
      <el-select v-model="dash.refresh" style="width: 130px" title="查看页打开期间的定时刷新间隔">
        <el-option label="不定时刷新" :value="0" />
        <el-option label="每 1 分钟" :value="1" />
        <el-option label="每 5 分钟" :value="5" />
        <el-option label="每 30 分钟" :value="30" />
        <el-option label="每小时" :value="60" />
        <el-option label="每天" :value="1440" />
      </el-select>
      <el-button :loading="refreshing" @click="refreshAll"><AppIcon name="refresh" :size="15" class="btn-ico" />刷新数据</el-button>
      <el-button @click="saveAndView">预览</el-button>
      <el-button type="primary" :loading="saving" @click="save">保存</el-button>
      <span class="ed-tip">从左侧拖拽组件到画布，选中组件后在右侧配置数据与样式</span>
    </div>

    <div class="ed-body">
      <div class="ed-left">
        <div class="panel-title">组件库</div>
        <div v-for="g in paletteGroups" :key="g.title">
          <div class="palette-group-title">{{ g.title }}</div>
          <div
            v-for="p in g.items"
            :key="p.key"
            class="palette-item"
            draggable="true"
            @dragstart="dragPayload = p"
          >
            <span class="pi-icon"><AppIcon :name="p.icon" :size="22" /></span>{{ p.label }}
          </div>
        </div>
        <el-alert
          v-if="llmMock"
          type="info"
          :closable="false"
          title="AI 未配置，智能解读为模拟模式"
          style="margin-top: 12px"
        />
      </div>

      <div class="ed-center" @dragover.prevent @drop="onDrop">
        <div :style="{ minHeight: canvasMinHeight }">
          <GridLayout
            v-model:layout="layout"
            :col-num="12"
            :row-height="30"
            :margin="[10, 10]"
            is-draggable
            is-resizable
            vertical-compact
            use-css-transforms
          >
            <template #item="{ item }">
              <div class="comp-card" :class="{ selected: item.i === selectedId }" @click.stop="select(item.i)">
              <div class="comp-head">
                <span class="comp-title" :style="titleStyle(item)" title="双击重命名" @dblclick.stop="renameItem(item)">{{ item.title || '未命名组件' }}</span>
                <div class="comp-ops">
                  <el-tag v-if="chartLoading[item.i]" size="small" type="info">加载中</el-tag>
                  <el-button v-if="item.type !== 'text'" link size="small" type="primary" @click.stop="openAi(item)">
                    <AppIcon name="robot" :size="14" class="op-ico" />AI
                  </el-button>
                  <el-button link size="small" @click.stop="renameItem(item)"><AppIcon name="edit" :size="14" /></el-button>
                  <el-button link size="small" type="danger" @click.stop="removeItem(item.i)"><AppIcon name="close" :size="14" /></el-button>
                </div>
              </div>
                <div class="comp-body">
                  <ChartRenderer :item="item" :data="chartData[item.i]" />
                </div>
              </div>
            </template>
          </GridLayout>
        </div>
      </div>

      <div class="ed-right">
        <template v-if="selected">
          <el-tabs v-model="propTab">
            <el-tab-pane v-if="selected.type !== 'text'" label="数据" name="data">
              <el-form label-position="top" size="small">
                <el-form-item label="数据集">
                  <el-select v-model="selected.datasetId" style="width: 100%" placeholder="选择数据集" @change="onDatasetChange">
                    <el-option v-for="d in datasets" :key="d.id" :value="d.id" :label="`${d.name}（${kindLabel(d.kind)}）`" />
                  </el-select>
                </el-form-item>

                <template v-if="selected && sqlParamsOf(selected.datasetId).length">
                  <div class="group-title">SQL 参数占位</div>
                  <div v-for="p in sqlParamsOf(selected.datasetId)" :key="p.name" class="row-line">
                    <el-tag style="width: 96px; text-align: center; flex: none" :title="'{' + p.name + '}'">{{ p.label && p.label !== p.name ? p.label : phTag(p.name) }}</el-tag>
                    <el-input
                      :model-value="paramValue(selected.datasetId, p.name)"
                      :placeholder="p.default ? `默认 ${p.default}，可覆盖` : '必填，如 2026-01-01'"
                      clearable
                      style="flex: 1"
                      @update:model-value="(v) => setParam(selected.datasetId, p.name, v)"
                    />
                  </div>
                  <div class="tips">留空时使用数据集里配置的默认值；填写后随报表保存，图表即时刷新</div>
                </template>

                <div class="group-title">维度（分类轴）</div>
                <el-alert
                  v-if="selected.datasetId && !fields.length"
                  type="info"
                  :closable="false"
                  style="margin-bottom: 6px"
                  :title="fieldsHint"
                />
                <div v-for="(d, idx) in selected.data.dimensions" :key="idx" class="row-line">
                  <el-select
                    v-model="d.field"
                    placeholder="字段"
                    filterable
                    :loading="!!fieldsLoadingMap[selected.datasetId]"
                    style="flex: 1"
                    @visible-change="onFieldsSelectOpen"
                  >
                    <el-option v-for="f in fields" :key="f.name" :value="f.name" :label="fieldLabel(f)" />
                  </el-select>
                  <el-select v-model="d.grain" placeholder="原始值" clearable style="width: 92px">
                    <el-option label="年" value="year" />
                    <el-option label="季度" value="quarter" />
                    <el-option label="月" value="month" />
                    <el-option label="日" value="day" />
                  </el-select>
                  <el-button link type="danger" @click="selected.data.dimensions.splice(idx, 1)"><AppIcon name="close" :size="13" /></el-button>
                </div>
                <el-button size="small" style="width: 100%" @click="selected.data.dimensions.push({ field: '', grain: null })">
                  ＋ 添加维度
                </el-button>

                <div class="group-title">度量（数值）</div>
                <div v-for="(m, idx) in selected.data.measures" :key="idx" class="mea-block">
                  <div class="row-line">
                    <el-select v-model="m.field" placeholder="字段" filterable style="flex: 1">
                      <el-option label="*（记录数）" value="*" />
                      <el-option v-for="f in fields" :key="f.name" :value="f.name" :label="fieldLabel(f)" />
                    </el-select>
                    <el-select v-model="m.agg" style="width: 90px">
                      <el-option label="求和" value="sum" />
                      <el-option label="平均" value="avg" />
                      <el-option label="计数" value="count" />
                      <el-option label="去重计数" value="count_distinct" />
                      <el-option label="最大" value="max" />
                      <el-option label="最小" value="min" />
                    </el-select>
                    <el-button link type="danger" @click="selected.data.measures.splice(idx, 1)"><AppIcon name="close" :size="13" /></el-button>
                  </div>
                  <el-input
                    v-model="m.alias"
                    placeholder="显示名（图例/表头），如：不含税销售额"
                    size="small"
                    clearable
                    style="width: 100%; margin-bottom: 6px"
                  />
                </div>
                <el-button size="small" style="width: 100%" @click="selected.data.measures.push({ field: '', agg: 'sum' })">
                  ＋ 添加度量
                </el-button>

                <div class="group-title">过滤条件</div>
                <div v-for="(f, idx) in selected.data.filters" :key="idx" class="row-line" style="flex-wrap: wrap">
                  <el-select v-model="f.field" placeholder="字段" filterable style="width: 130px">
                    <el-option v-for="x in fields" :key="x.name" :value="x.name" :label="x.alias ? `${x.name}（${x.alias}）` : x.name" />
                  </el-select>
                  <el-select v-model="f.op" style="width: 90px">
                    <el-option label="等于" value="eq" />
                    <el-option label="不等于" value="ne" />
                    <el-option label="大于" value="gt" />
                    <el-option label="大于等于" value="ge" />
                    <el-option label="小于" value="lt" />
                    <el-option label="小于等于" value="le" />
                    <el-option label="包含" value="like" />
                    <el-option label="介于" value="between" />
                    <el-option label="为空" value="null" />
                    <el-option label="非空" value="notnull" />
                  </el-select>
                  <el-input v-if="f.op === 'between'" v-model="f.value" placeholder="起始值" style="width: 88px" />
                  <el-input v-if="f.op === 'between'" v-model="f.value2" placeholder="结束值" style="width: 88px" />
                  <el-input v-else-if="!['null', 'notnull'].includes(f.op)" v-model="f.value" placeholder="值（多个用,分隔）" style="flex: 1" />
                  <el-button link type="danger" @click="selected.data.filters.splice(idx, 1)"><AppIcon name="close" :size="13" /></el-button>
                </div>
                <el-button size="small" style="width: 100%" @click="selected.data.filters.push({ field: '', op: 'eq', value: '' })">
                  ＋ 添加过滤
                </el-button>

                <template v-if="selected.type === 'chart' || selected.type === 'table'">
                  <div class="group-title">数据下钻</div>
                  <div style="display: flex; align-items: center; gap: 10px">
                    <el-switch v-model="selected.data.drill.enabled" />
                    <span class="tips">开启后查看页点击数据项逐级下钻，面包屑可回退</span>
                  </div>
                  <template v-if="selected.data.drill.enabled">
                    <div class="tips" style="margin: 6px 0">
                      第 1 级为当前第一维度{{ selected.data.dimensions[0]?.field ? `（${selected.data.dimensions[0].field}）` : '（尚未配置）' }}；日期字段可选粒度；「明细列表」只能作为末级（汇总→明细）
                    </div>
                    <div v-for="(lv, idx) in selected.data.drill.levels" :key="idx" class="row-line" style="flex-wrap: wrap">
                      <el-tag size="small" style="flex: none">第 {{ idx + 2 }} 级</el-tag>
                      <el-select v-model="lv.kind" style="width: 100px" @change="onDrillKindChange(lv, idx)">
                        <el-option label="维度汇总" value="dim" />
                        <el-option label="明细列表" value="detail" />
                      </el-select>
                      <template v-if="lv.kind === 'dim'">
                        <el-select v-model="lv.field" placeholder="字段" filterable style="flex: 1">
                          <el-option v-for="f in fields" :key="f.name" :value="f.name" :label="f.alias ? `${f.name}（${f.alias}）` : f.name" />
                        </el-select>
                        <el-select v-model="lv.grain" placeholder="原始值" clearable style="width: 92px">
                          <el-option label="年" value="year" />
                          <el-option label="季度" value="quarter" />
                          <el-option label="月" value="month" />
                          <el-option label="日" value="day" />
                        </el-select>
                      </template>
                      <el-select
                        v-else
                        v-model="lv.fields"
                        multiple
                        filterable
                        collapse-tags
                        placeholder="明细字段（可多选）"
                        style="flex: 1"
                      >
                        <el-option v-for="f in fields" :key="f.name" :value="f.name" :label="f.alias ? `${f.name}（${f.alias}）` : f.name" />
                      </el-select>
                      <el-button link type="danger" @click="selected.data.drill.levels.splice(idx, 1)"><AppIcon name="close" :size="13" /></el-button>
                    </div>
                    <el-button
                      size="small"
                      style="width: 100%"
                      :disabled="lastDrillIsDetail"
                      @click="selected.data.drill.levels.push({ kind: 'dim', field: '', grain: null })"
                    >
                      ＋ 添加下钻层级
                    </el-button>
                    <div class="tips">启用下钻后，查看页点击优先下钻（不触发点击联动）</div>
                  </template>
                </template>

                <template v-if="selected.type !== 'text'">
                  <div class="group-title">异常告警</div>
                  <div class="row-line">
                    <el-select
                      v-model="selected.data.alerts.stale.field"
                      placeholder="数据延迟检查：日期字段"
                      filterable
                      clearable
                      style="flex: 1"
                    >
                      <el-option v-for="f in fields" :key="f.name" :value="f.name" :label="f.alias ? `${f.name}（${f.alias}）` : f.name" />
                    </el-select>
                    <el-input-number v-model="selected.data.alerts.stale.hours" :min="0" :max="720" style="width: 110px" />
                    <span class="tips">小时</span>
                  </div>
                  <div class="tips" style="margin-bottom: 6px">最新数据超过该小时数未更新即告警；小时为 0 或不选字段 = 不检查</div>
                  <div v-for="(r, idx) in selected.data.alerts.rules" :key="idx" class="row-line" style="flex-wrap: wrap">
                    <el-select v-model="r.key" placeholder="度量" style="width: 150px">
                      <el-option
                        v-for="m in selected.data.measures"
                        :key="`${m.field}::${m.agg}`"
                        :value="`${m.field}::${m.agg}`"
                        :label="m.alias || `${m.field}（${AGG_LABEL[m.agg] || m.agg}）`"
                      />
                    </el-select>
                    <el-select v-model="r.agg" style="width: 84px">
                      <el-option label="合计" value="sum" />
                      <el-option label="最大" value="max" />
                      <el-option label="最小" value="min" />
                    </el-select>
                    <el-select v-model="r.op" style="width: 84px">
                      <el-option label="大于" value="gt" />
                      <el-option label="小于" value="lt" />
                    </el-select>
                    <el-input v-model="r.value" placeholder="阈值" style="width: 100px" />
                    <el-button link type="danger" @click="selected.data.alerts.rules.splice(idx, 1)"><AppIcon name="close" :size="13" /></el-button>
                  </div>
                  <el-button
                    size="small"
                    style="width: 100%"
                    @click="selected.data.alerts.rules.push({ key: '', agg: 'sum', op: 'gt', value: '' })"
                  >
                    ＋ 添加阈值规则
                  </el-button>
                  <div class="tips">查看页每次取数后自动检查；查询失败 / 数据延迟 / 超阈值会在报表顶部与组件上的告警标记中提示</div>
                </template>

                <div class="group-title">排序 / 条数</div>
                <div class="row-line">
                  <el-select v-model="sortFieldTmp" placeholder="排序字段（可选）" clearable style="flex: 1" @change="onSortPick">
                    <el-option v-for="s in sortOptions" :key="s.value" :value="s.value" :label="s.label" />
                  </el-select>
                  <el-select
                    :model-value="selected.data.sorts[0]?.dir || 'desc'"
                    style="width: 80px"
                    :disabled="!selected.data.sorts.length"
                    @update:model-value="onSortDir"
                  >
                    <el-option label="升序" value="asc" />
                    <el-option label="降序" value="desc" />
                  </el-select>
                </div>
                <el-form-item label="返回条数上限" style="margin-top: 8px">
                  <el-input-number v-model="selected.data.limit" :min="10" :max="10000" :step="100" style="width: 100%" />
                </el-form-item>
              </el-form>
            </el-tab-pane>

            <el-tab-pane label="样式" name="style">
              <el-form label-position="top" size="small">
                <el-form-item label="标题">
                  <el-input v-model="selected.title" placeholder="组件标题" />
                </el-form-item>
                <el-form-item label="标题样式">
                  <div style="display: flex; gap: 8px; align-items: center; width: 100%">
                    <el-radio-group v-model="selected.style.titleAlign" size="small">
                      <el-radio-button value="left">左</el-radio-button>
                      <el-radio-button value="center">居中</el-radio-button>
                      <el-radio-button value="right">右</el-radio-button>
                    </el-radio-group>
                    <el-checkbox v-model="selected.style.titleBold" size="small">加粗</el-checkbox>
                    <el-color-picker v-model="selected.style.titleColor" size="small" />
                  </div>
                  <div class="tips" style="width: 100%">对齐 / 加粗 / 颜色，保存报表后查看页同步生效</div>
                </el-form-item>

                    <el-form-item label="点击联动">
                      <div style="display: flex; align-items: center; gap: 10px; width: 100%">
                        <el-switch v-model="selected.style.linkEnabled" />
                        <span class="tips">开启后，查看报表时点击本图表的数据项（柱/扇区等），报表内含同名字段的其他组件会按该值过滤刷新；点击图表空白处取消</span>
                      </div>
                    </el-form-item>
                <template v-if="selected.type === 'text'">
                  <el-form-item label="文本内容（支持 Markdown）">
                    <el-input v-model="selected.style.content" type="textarea" :rows="8" />
                  </el-form-item>
                </template>

                <template v-else>
                  <el-form-item v-if="selected.type === 'chart'" label="配色方案">
                    <el-select v-model="selected.style.palette" style="width: 100%">
                      <el-option label="经典蓝" value="default" />
                      <el-option label="商务" value="business" />
                      <el-option label="清新" value="fresh" />
                      <el-option label="暮色" value="dusk" />
                    </el-select>
                  </el-form-item>
                  <el-form-item v-if="selected.type === 'chart'" label="显示图例">
                    <el-switch v-model="selected.style.legend" />
                  </el-form-item>
                  <el-form-item v-if="selected.subtype === 'line' || selected.subtype === 'area'" label="平滑曲线">
                    <el-switch v-model="selected.style.smooth" />
                  </el-form-item>
                  <el-form-item v-if="selected.subtype === 'bar'" label="条形图（横向）">
                    <el-switch v-model="selected.style.horizontal" />
                  </el-form-item>
                  <el-form-item v-if="selected.subtype === 'bar'" label="堆叠">
                    <el-switch v-model="selected.style.stack" />
                  </el-form-item>
                  <el-form-item v-if="selected.subtype === 'pie'" label="环形图">
                    <el-switch v-model="selected.style.donut" />
                  </el-form-item>
                  <template v-if="selected.type === 'kpi'">
                    <el-form-item label="数值格式">
                      <el-select v-model="selected.style.valueFormat" style="width: 100%">
                        <el-option label="数值" value="number" />
                        <el-option label="金额（万/亿）" value="money" />
                        <el-option label="百分比" value="percent" />
                      </el-select>
                    </el-form-item>
                    <el-form-item label="单位后缀">
                      <el-input v-model="selected.style.suffix" placeholder="如：元、件、单" />
                    </el-form-item>
                    <el-form-item label="指标说明">
                      <el-input v-model="selected.style.label" placeholder="默认使用度量别名" />
                    </el-form-item>
                    <el-form-item label="同比涨跌">
                      <div style="display: flex; gap: 8px; width: 100%">
                        <el-input
                          v-model="selected.style.trendText"
                          placeholder="如：▲ 12.5% 同比（留空不显示）"
                          style="flex: 1"
                        />
                        <el-color-picker v-model="selected.style.trendColor" show-alpha style="flex: none" />
                      </div>
                      <div class="tips" style="width: 100%">显示在指标卡数值下方；▲/↑ 常配红色表示增长，▼/↓ 常配绿色表示下降</div>
                    </el-form-item>
                  </template>
                </template>
              </el-form>
            </el-tab-pane>
          </el-tabs>
        </template>
        <template v-else-if="dashParamDatasets.length">
          <div class="panel-title">SQL 参数占位</div>
          <template v-for="ds in dashParamDatasets" :key="ds.id">
            <div class="group-title">数据集：{{ ds.name }}</div>
            <div v-for="p in sqlParamsOf(ds.id)" :key="p.name" class="row-line">
              <el-tag style="width: 96px; text-align: center; flex: none" :title="'{' + p.name + '}'">{{ p.label && p.label !== p.name ? p.label : phTag(p.name) }}</el-tag>
              <el-input
                :model-value="paramValue(ds.id, p.name)"
                :placeholder="p.default ? `默认 ${p.default}，可覆盖` : '必填，如 2026-01-01'"
                clearable
                style="flex: 1"
                @update:model-value="(v) => setParam(ds.id, p.name, v)"
              />
            </div>
          </template>
          <div class="tips">填写后图表自动刷新并随报表保存；点击画布中的组件可继续配置数据与样式</div>
        </template>
        <el-empty v-else description="点击画布中的组件进行配置" :image-size="80" style="margin-top: 80px" />
      </div>
    </div>

    <AIAnalysis ref="aiRef" />
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { GridLayout } from 'grid-layout-plus'
import api from '../api'
import { ElMessage, ElMessageBox } from 'element-plus'
import ChartRenderer from '../components/ChartRenderer.vue'
import AIAnalysis from '../components/AIAnalysis.vue'
import AppIcon from '../components/AppIcon.vue'
import { datasetSqlParams } from '../utils/sqlParams'
import { setDatasetMetas } from '../utils/fieldMeta'

const route = useRoute()
const router = useRouter()
const dashId = route.params.id

const dash = reactive({ name: '', description: '', params: {}, refresh: 0 })
const layout = ref([])
const datasets = ref([])
const fieldsCache = reactive({})
const selectedId = ref(null)
const chartData = reactive({})
const chartLoading = reactive({})
const chartHash = reactive({})
const saving = ref(false)
const refreshing = ref(false)
const llmMock = ref(true)
const propTab = ref('data')
const sortFieldTmp = ref('')
const dragPayload = ref(null)
let uid = Date.now()
let fetchTimer = null

const paletteGroups = [
  {
    title: '基础图表',
    items: [
      { key: 'line', icon: 'chart-line', label: '折线图', type: 'chart', subtype: 'line' },
      { key: 'bar', icon: 'chart-bar', label: '柱状图', type: 'chart', subtype: 'bar' },
      { key: 'stackbar', icon: 'chart-stackbar', label: '堆积柱图', type: 'chart', subtype: 'stackbar' },
      { key: 'hbar', icon: 'chart-bar', label: '条形图', type: 'chart', subtype: 'hbar' },
      { key: 'area', icon: 'chart-area', label: '面积图', type: 'chart', subtype: 'area' },
      { key: 'pie', icon: 'chart-pie', label: '饼图', type: 'chart', subtype: 'pie' },
      { key: 'rose', icon: 'chart-rose', label: '玫瑰图', type: 'chart', subtype: 'rose' },
    ],
  },
  {
    title: '高级图表',
    items: [
      { key: 'radar', icon: 'chart-radar', label: '雷达图', type: 'chart', subtype: 'radar' },
      { key: 'scatter', icon: 'chart-scatter', label: '散点图', type: 'chart', subtype: 'scatter' },
      { key: 'bubble', icon: 'chart-bubble', label: '气泡图', type: 'chart', subtype: 'bubble' },
      { key: 'funnel', icon: 'chart-funnel', label: '漏斗图', type: 'chart', subtype: 'funnel' },
      { key: 'gauge', icon: 'gauge', label: '仪表盘', type: 'chart', subtype: 'gauge' },
      { key: 'calendar', icon: 'calendar', label: '日历热力图', type: 'chart', subtype: 'calendar' },
      { key: 'sankey', icon: 'sankey', label: '桑基图', type: 'chart', subtype: 'sankey' },
      { key: 'sunburst', icon: 'sunburst', label: '旭日图', type: 'chart', subtype: 'sunburst' },
      { key: 'treemap', icon: 'treemap', label: '矩形树图', type: 'chart', subtype: 'treemap' },
      { key: 'wordcloud', icon: 'wordcloud', label: '词云图', type: 'chart', subtype: 'wordcloud' },
      { key: 'rank', icon: 'rank', label: '排行榜', type: 'chart', subtype: 'rank' },
    ],
  },
  {
    title: '其他',
    items: [
      { key: 'kpi', icon: 'kpi', label: '指标卡', type: 'kpi' },
      { key: 'table', icon: 'table', label: '数据表', type: 'table' },
      { key: 'text', icon: 'text', label: '文本', type: 'text' },
    ],
  },
]

const KIND_LABEL = { table: '表', view: '视图', proc: '存储过程', sql: 'SQL' }
const kindLabel = (k) => KIND_LABEL[k] || k

// 字段下拉显示：原始名（别名）(类型)，别名来自数据集的字段语义标注
const fieldLabel = (f) => `${f.name}${f.alias ? `（${f.alias}）` : ''} (${f.type})`

const AGG_LABEL = { sum: '求和', avg: '平均', count: '计数', count_distinct: '去重计数', max: '最大', min: '最小' }
const phTag = (n) => '{' + n + '}'

const selected = computed(() => layout.value.find((x) => x.i === selectedId.value))
const dashParamDatasets = computed(() => datasets.value.filter((d) => sqlParamsOf(d.id).length))
const fields = computed(() => fieldsCache[selected.value?.datasetId] || [])
const sortOptions = computed(() => {
  const out = []
  for (const d of selected.value?.data?.dimensions || []) {
    if (d.field) out.push({ value: 'dim:' + d.field, label: '维度: ' + d.field })
  }
  for (const m of selected.value?.data?.measures || []) {
    if (m.field) out.push({ value: 'mea:' + m.field, label: '度量: ' + m.field })
  }
  return out
})


async function load() {
  datasets.value = await api.get('/datasets')
  setDatasetMetas(datasets.value)
  try {
    const res = await api.get('/llm/settings')
    llmMock.value = res.mock_mode
  } catch {
    llmMock.value = true
  }
  const d = await api.get(`/dashboards/${dashId}`)
  dash.name = d.name
  dash.description = d.description || ''
  let parsed = {}
  try {
    parsed = JSON.parse(d.layout || '{}')
  } catch {
    parsed = {}
  }
  layout.value = parsed.items || []
  dash.params = parsed.params || {} // 报表级 SQL 参数取值
  dash.refresh = parsed.refresh?.interval || 0 // 定时刷新间隔（分钟）
  refreshAll()
}

function refreshAll() {
  Object.keys(chartHash).forEach((k) => delete chartHash[k])
  fetchChanged()
}

const cfgHash = (it) => JSON.stringify([it.datasetId, it.data])

function fetchChanged() {
  for (const it of layout.value) {
    if (it.type === 'text') continue
    const h = cfgHash(it)
    if (chartHash[it.i] === h) continue
    if (!it.datasetId) continue
    chartHash[it.i] = h
    fetchItem(it)
  }
}

async function fetchItem(it) {
  chartLoading[it.i] = true
  try {
    chartData[it.i] = await api.post('/charts/data', {
      dataset_id: it.datasetId,
      dimensions: it.data.dimensions,
      measures: it.data.measures,
      filters: it.data.filters,
      sorts: it.data.sorts,
      limit: it.data.limit,
      params: paramsForDataset(it.datasetId),
      nocache: true, // 编辑器始终直连源库，避免缓存误导配置
    })
  } catch {
    chartData[it.i] = { columns: [], rows: [] }
  } finally {
    chartLoading[it.i] = false
  }
}

// —— 报表级 SQL 参数：按数据集取值，空值交由数据集默认值兜底 ——
function datasetById(dsId) {
  return datasets.value.find((d) => d.id === dsId)
}

function sqlParamsOf(dsId) {
  return datasetSqlParams(datasetById(dsId))
}

function paramsForDataset(dsId) {
  const out = {}
  for (const p of sqlParamsOf(dsId)) {
    const v = dash.params[`${dsId}.${p.name}`]
    if (v !== undefined && v !== null && v !== '') out[p.name] = v
  }
  return Object.keys(out).length ? out : null
}

function paramValue(dsId, name) {
  return dash.params[`${dsId}.${name}`] ?? ''
}

function setParam(dsId, name, value) {
  dash.params[`${dsId}.${name}`] = value
  // 该数据集下的组件全部重新查询；字段列表为空时（此前缺参数）一并重取
  for (const it of layout.value) {
    if (it.datasetId === dsId) delete chartHash[it.i]
  }
  if (!(fieldsCache[dsId] || []).length) getFields(dsId)
  fetchChanged()
}

watch(layout, () => {
  clearTimeout(fetchTimer)
  fetchTimer = setTimeout(fetchChanged, 400)
}, { deep: true })

onBeforeUnmount(() => clearTimeout(fetchTimer))

function select(i) {
  selectedId.value = i
  propTab.value = 'data'
  const it = layout.value.find((x) => x.i === i)
  if (it) {
    // 种子/旧报表的组件 data 可能缺键（如 filters/sorts），统一补齐避免配置面板渲染报错
    it.data = it.data || {}
    it.data.dimensions = it.data.dimensions || []
    it.data.measures = it.data.measures || []
    it.data.filters = it.data.filters || []
    it.data.sorts = it.data.sorts || []
    if (it.data.limit == null) it.data.limit = 1000
    it.data.drill = it.data.drill || { enabled: false, levels: [] }
    it.data.alerts = it.data.alerts || { stale: { field: '', hours: 0 }, rules: [] }
    it.data.alerts.stale = it.data.alerts.stale || { field: '', hours: 0 }
    it.data.alerts.rules = it.data.alerts.rules || []
    it.style = it.style || {}
    if (it.style.titleAlign === undefined) it.style.titleAlign = 'left'
    if (it.style.titleBold === undefined) it.style.titleBold = true
    if (it.style.titleColor === undefined) it.style.titleColor = ''
  }
}

// 组件标题样式（对齐/加粗/颜色），画布与查看页共用同一套取值
const titleStyle = (item) => ({
  textAlign: item.style?.titleAlign || 'left',
  fontWeight: item.style?.titleBold === false ? 500 : 700,
  color: item.style?.titleColor || '',
  flex: 1,
})

// 画布最小高度：内容高度 + 底部预留空白，保证随时可以向下拖放新组件
const canvasMinHeight = computed(() => {
  const rows = layout.value.reduce((m, it) => Math.max(m, (it.y || 0) + (it.h || 0)), 0)
  return `${rows * 40 + 320}px`
})

function removeItem(i) {
  layout.value = layout.value.filter((x) => x.i !== i)
  delete chartData[i]
  delete chartHash[i]
  if (selectedId.value === i) selectedId.value = null
}

// 重命名组件：双击标题或改名按钮
async function renameItem(item) {
  try {
    const { value } = await ElMessageBox.prompt('请输入新的名称（显示在组件标题与报表中）', '重命名', {
      inputValue: item.title || '',
      inputPattern: /\S/,
      inputErrorMessage: '名称不能为空',
    })
    item.title = value.trim()
    ElMessage.success('已重命名，记得保存报表')
  } catch {
    /* 取消 */
  }
}

const fieldsLoadingMap = reactive({})
const fieldsHint = computed(() => {
  const ds = datasets.value.find((d) => d.id === selected.value?.datasetId)
  if (fieldsLoadingMap[selected.value?.datasetId]) return '正在加载字段…'
  if (ds && datasetSqlParams(ds).length) return '该数据集含 SQL 参数，请先在上方填写参数值（如 T1 = 2026-07-01），字段将自动加载'
  return '暂无字段：数据源可能不可用，或数据集执行失败，请到「数据集」页预览排查'
})

function onFieldsSelectOpen(open) {
  const it = selected.value
  if (open && it?.datasetId && !(fieldsCache[it.datasetId] || []).length) getFields(it.datasetId)
}

async function getFields(dsId) {
  if (!dsId) return
  fieldsLoadingMap[dsId] = true
  try {
    fieldsCache[dsId] = await api.post(`/datasets/${dsId}/fields`, { params: paramsForDataset(dsId) })
  } catch {
    // 参数未填时无法取数推断字段，先置空；参数填写后会自动重试
    fieldsCache[dsId] = fieldsCache[dsId] || []
  } finally {
    fieldsLoadingMap[dsId] = false
  }
}

function onDatasetChange() {
  getFields(selected.value?.datasetId)
}

// —— 数据下钻：多级路径配置（第 1 级固定为第一维度）——
const lastDrillIsDetail = computed(() => {
  const ls = selected.value?.data?.drill?.levels || []
  return ls.length > 0 && ls[ls.length - 1].kind === 'detail'
})

function onDrillKindChange(lv, idx) {
  if (lv.kind === 'detail') {
    lv.fields = lv.fields || []
    selected.value.data.drill.levels.splice(idx + 1) // 明细列表只能作为末级
  }
}

function onSortPick(v) {
  const it = selected.value
  if (!it) return
  if (!v) {
    it.data.sorts = []
    return
  }
  const field = v.slice(4)
  it.data.sorts = [{ field, dir: 'desc' }]
}

function onSortDir(dir) {
  const it = selected.value
  if (it?.data?.sorts?.length) it.data.sorts[0].dir = dir
}

function onDrop(e) {
  const p = dragPayload.value
  dragPayload.value = null
  if (!p) return
  // 关键：坐标要加回画布滚动偏移，否则滚动后拖放的行号错位，画布无法向下延展
  const el = e.currentTarget
  const rect = el.getBoundingClientRect()
  const margin = 10
  const colW = (rect.width - margin * 13) / 12
  const gx = Math.max(0, Math.min(11, Math.round((e.clientX - rect.left + el.scrollLeft - margin) / (colW + margin))))
  const gy = Math.max(0, Math.round((e.clientY - rect.top + el.scrollTop - margin) / (30 + margin)))
  addItem(p, gx, gy)
}

function addItem(p, x, y) {
  uid += 1
  const it = {
    i: 'u' + uid,
    x,
    y,
    w: p.type === 'kpi' ? 3 : p.type === 'table' ? 6 : 4,
    h: p.type === 'kpi' ? 5 : p.type === 'text' ? 6 : 10,
    type: p.type,
    subtype: p.subtype,
    title: p.label,
    datasetId: datasets.value[0]?.id || null,
    data: { dimensions: [], measures: [], filters: [], sorts: [], limit: 1000, drill: { enabled: false, levels: [] } },
    style: { palette: 'default', legend: true },
  }
  if (p.type === 'text') {
    it.style.content = '### 文本组件\n在此编辑说明文字，支持 **Markdown** 语法。'
  }
  layout.value.push(it)
  selectedId.value = it.i
  getFields(it.datasetId)
}

async function save() {
  saving.value = true
  try {
    await api.put(`/dashboards/${dashId}`, {
      name: dash.name,
      description: dash.description,
      layout: {
        version: 1,
        grid: { cols: 12, rowHeight: 30 },
        items: layout.value,
        params: dash.params,
        refresh: { interval: dash.refresh || 0 },
      },
    })
    ElMessage.success('保存成功')
  } catch {
    /* 拦截器已提示 */
  } finally {
    saving.value = false
  }
}

async function saveAndView() {
  await save()
  router.push(`/view/${dashId}`)
}

/* ---------------- AI 分析抽屉（共享组件） ---------------- */
const aiRef = ref(null)

function openAi(item) {
  aiRef.value?.open(item, () => chartData[item.i])
}

onMounted(load)
</script>

<style scoped>
.editor-page { height: 100%; display: flex; flex-direction: column; overflow: hidden; }

/* ---- 顶部工具栏 ---- */
.ed-toolbar {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 16px;
  background: var(--mb-surface);
  border-bottom: 1px solid var(--mb-border);
  box-shadow: var(--mb-shadow-sm);
  position: relative;
  z-index: 5;
  flex: none;
}
.ed-divider { width: 1px; height: 22px; background: var(--mb-border-strong); flex: none; }
.ed-tip {
  color: var(--mb-text-3);
  font-size: var(--mb-fs-tiny);
  letter-spacing: 0.01em;
  margin-left: auto;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.ed-body { flex: 1; display: flex; min-height: 0; }

/* ---- 左栏：组件库 ---- */
.ed-left {
  width: 190px;
  flex: none;
  background: var(--mb-surface);
  border-right: 1px solid var(--mb-border);
  padding: 14px;
  overflow: auto;
}
.panel-title {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: var(--mb-fs-small);
  font-weight: 700;
  letter-spacing: 0.02em;
  color: var(--mb-text);
  margin-bottom: 12px;
}
.panel-title::before {
  content: '';
  width: 4px;
  height: 14px;
  border-radius: 4px;
  background: linear-gradient(180deg, var(--iris-300), var(--iris-600));
  flex: none;
}
.palette-group-title {
  font-size: var(--mb-fs-tiny);
  font-weight: 600;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: var(--mb-text-3);
  margin: 16px 0 8px;
}

/* ---- 中栏：画布（细点阵网格） ---- */
.ed-center {
  flex: 1;
  overflow: auto;
  min-width: 0;
  background-color: var(--minibi-bg, var(--mb-bg));
  background-image: radial-gradient(circle, var(--mb-border-strong) 1px, transparent 1.5px);
  background-size: 22px 22px;
  transition: background-color var(--mb-dur) var(--mb-ease);
}
/* 拖拽占位 / 缩放手柄 / 拖拽中组件：主色反馈 */
.ed-center :deep(.vgl-layout) {
  --vgl-placeholder-bg: var(--mb-primary);
  --vgl-placeholder-opacity: 14%;
  --vgl-resizer-border-color: var(--mb-primary);
}
.ed-center :deep(.vgl-item--placeholder) {
  border-radius: var(--mb-r-md);
  box-shadow: inset 0 0 0 1.5px var(--mb-primary);
}
.ed-center :deep(.vgl-item--dragging .comp-card),
.ed-center :deep(.vgl-item--resizing .comp-card) {
  border-color: var(--mb-primary);
  box-shadow: var(--mb-shadow-lg);
}

/* ---- 右栏：配置面板 ---- */
.ed-right {
  width: 300px;
  flex: none;
  background: var(--mb-surface);
  border-left: 1px solid var(--mb-border);
  padding: 14px 16px;
  overflow: auto;
}
.group-title {
  font-size: var(--mb-fs-tiny);
  font-weight: 600;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: var(--mb-text-3);
  margin: 16px 0 8px;
}
.row-line { display: flex; gap: 6px; align-items: center; margin-bottom: 6px; }
.tips { font-size: var(--mb-fs-tiny); color: var(--mb-text-3); line-height: 1.6; }
.comp-title { cursor: text; }

/* ---- 组件库图标（AppIcon SVG）：居中着色，hover 跟随主色 ---- */
.palette-item .pi-icon {
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--mb-text-2);
  transition: color var(--mb-dur-fast) var(--mb-ease);
}
.palette-item:hover .pi-icon { color: var(--mb-primary); }

/* ---- 按钮内图标基线对齐 ---- */
.btn-ico { margin-right: 6px; vertical-align: -2px; }
.op-ico { margin-right: 3px; vertical-align: -2px; }
</style>
