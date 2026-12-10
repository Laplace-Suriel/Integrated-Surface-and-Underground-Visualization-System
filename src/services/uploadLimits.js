import { ref } from 'vue'
import { backendJson } from './localBackend.js'

export const uploadLimitText = ref('以本地服务配置为准')
export const tilingLimitText = ref('以本地服务配置为准')

export async function loadUploadLimits() {
  let limits
  try {
    limits = await backendJson('/api/config')
  } catch (error) {
    if (error.message === 'Not Found') {
      throw new Error('本地后端缺少上传配置接口，请重启 FastAPI 后端后重试。')
    }
    throw error
  }
  if (!Number.isSafeInteger(limits.max_upload_bytes) || limits.max_upload_bytes <= 0 ||
      typeof limits.max_upload_label !== 'string') {
    throw new Error('无法读取上传上限，请检查本地后端配置。')
  }
  uploadLimitText.value = limits.max_upload_label
  if (Number.isSafeInteger(limits.max_tiling_points) && limits.max_tiling_points > 0) {
    tilingLimitText.value = `${limits.max_tiling_points.toLocaleString('zh-CN')} 个有效点`
  }
  return limits
}

export async function validateUploadSize(file) {
  const limits = await loadUploadLimits()
  if (file.size > limits.max_upload_bytes) {
    throw new Error(`单文件最大 ${limits.max_upload_label}`)
  }
}
