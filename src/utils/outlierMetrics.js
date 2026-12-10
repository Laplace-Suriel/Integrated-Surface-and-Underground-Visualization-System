export function outlierPercentText(analysis) {
  const stats = analysis?.outlier_analysis
  if (stats?.status !== 'ready' || !Number.isFinite(stats.ratio)) return '—'
  const percent = stats.ratio * 100
  return percent > 0 && percent < 0.01 ? '<0.01' : percent.toFixed(2)
}

export function outlierRatioText(analysis) {
  const percent = outlierPercentText(analysis)
  return percent === '—' ? '—' : `${percent}%${analysis.outlier_analysis.sampled ? '（抽样估计）' : ''}`
}

export function outlierNote(analysis) {
  const stats = analysis?.outlier_analysis
  if (!analysis) return '加载点云后计算疑似离群点比例。'
  if (!stats) return '旧记录未统计，请重新分析源文件。'
  if (stats.status !== 'ready') return '有效点不足 21 个，暂不计算离群点比例。'
  return `${stats.sampled ? '抽样估计' : '全量统计'} · 20 近邻，均值 + 2 倍标准差；仅提示疑似异常，不自动删点。`
}
