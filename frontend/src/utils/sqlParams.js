// SQL 数据集参数工具：从 SQL 文本识别 {参数名}，结合数据集默认值生成参数定义
export function extractParamNames(source = '') {
  const names = []
  for (const m of String(source).matchAll(/\{([A-Za-z0-9_\u3400-\u4dbf\u4e00-\u9fff]{1,50})\}/g)) {
    if (!['fn', 'd', 't', 'ts', 'oj', 'call'].includes(m[1].toLowerCase()) && !names.includes(m[1])) {
      names.push(m[1])
    }
  }
  return names
}

// 返回 [{ name, default, label, type }]；
// default 为数据集管理员配置的默认值（可为空串）；
// label 为管理员配置的显示名映射（缺省用参数名）；type: text | date | number（缺省 text）
export function datasetSqlParams(dataset) {
  if (!dataset || dataset.kind !== 'sql') return []
  const meta = {}
  for (const p of dataset.sql_params || []) {
    if (p && p.name) meta[p.name] = { value: p.value ?? '', label: p.label || '', type: p.type || 'text' }
  }
  return extractParamNames(dataset.source).map((n) => ({
    name: n,
    default: meta[n]?.value ?? '',
    label: meta[n]?.label || n,
    type: meta[n]?.type || 'text',
  }))
}
