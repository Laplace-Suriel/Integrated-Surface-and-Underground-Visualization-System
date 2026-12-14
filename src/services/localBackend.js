export async function backendJson(url, options = {}) {
  const response = await fetch(url, options)
  const data = await response.json().catch(() => null)
  if (!response.ok) throw new Error(typeof data?.detail === 'string' ? data.detail : `本地服务请求失败（${response.status}）`)
  if (!data) throw new Error('本地服务未返回有效数据，请检查后端和 /api 代理。')
  return data
}

export function uploadLocalFile(file, unit, onProgress, signal, kind) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    const abort = () => xhr.abort()
    if (signal.aborted) { reject(new DOMException('Aborted', 'AbortError')); return }
    signal.addEventListener('abort', abort, { once: true })
    const finish = callback => { signal.removeEventListener('abort', abort); callback() }
    xhr.open('POST', '/api/assets')
    xhr.responseType = 'json'
    xhr.upload.onprogress = event => { if (event.lengthComputable) onProgress(Math.round(100 * event.loaded / event.total)) }
    xhr.onload = () => finish(() => {
      if (xhr.status >= 200 && xhr.status < 300 && xhr.response?.id) resolve(xhr.response)
      else reject(new Error(typeof xhr.response?.detail === 'string' ? xhr.response.detail : `上传失败（${xhr.status}）`))
    })
    xhr.onerror = () => finish(() => reject(new Error('无法连接本地上传服务，请检查后端。')))
    xhr.onabort = () => finish(() => reject(new DOMException('Aborted', 'AbortError')))
    const body = new FormData()
    body.append('file', file)
    body.append('coordinate_unit', unit)
    if (kind) body.append('kind', kind)
    xhr.send(body)
  })
}
