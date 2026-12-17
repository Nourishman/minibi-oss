// 字段语义标注（别名/角色/格式）：各页面加载数据集列表后填充缓存，供表头别名与单元格格式使用
import { reactive } from 'vue'

const cache = reactive({})

export function setDatasetMetas(list) {
  for (const d of list || []) cache[d.id] = d.field_meta || {}
}

export function fieldMetaOf(dsId, name) {
  return (cache[dsId] || {})[name] || null
}

// 与后端 infer_role 保持一致：标注页展示默认角色用
export function inferRole(type) {
  const t = (type || '').toUpperCase()
  if (/DATE|TIME/.test(t)) return 'date'
  if (/INT|DEC|NUMERIC|FLOAT|DOUBLE|REAL|MONEY|BIT|NUMBER/.test(t)) return 'number'
  return 'dimension'
}

export const ROLE_LABEL = { dimension: '维度', number: '数值', date: '日期' }

export const NUMBER_FORMATS = [
  { value: '', label: '默认' },
  { value: 'money', label: '金额（万/亿）' },
  { value: 'percent', label: '百分比' },
  { value: 'num2', label: '两位小数' },
]

export const DATE_FORMATS = [
  { value: '', label: '默认' },
  { value: 'day', label: 'YYYY-MM-DD' },
  { value: 'month', label: 'YYYY-MM' },
  { value: 'year', label: 'YYYY' },
]
