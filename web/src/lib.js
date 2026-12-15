import { createClient } from '@supabase/supabase-js'

const env = import.meta.env
export const supabase = createClient(env.VITE_SUPABASE_URL, env.VITE_SUPABASE_PUBLISHABLE_KEY)

export async function api(path, method = 'GET', body) {
  const { data } = await supabase.auth.getSession()
  let response
  try {
    response = await fetch(`${env.VITE_API_URL.replace(/\/$/, '')}/api${path}`, {
      method,
      headers: { Authorization: `Bearer ${data.session?.access_token}`, 'Content-Type': 'application/json' },
      body: body && JSON.stringify(body),
    })
  } catch {
    throw new Error('Cannot reach KNOVA. Check your connection and try again.')
  }
  const result = await response.json().catch(() => ({}))
  if (!response.ok) {
    throw new Error(typeof result.detail === 'string' ? result.detail : 'Check what you entered and try again.')
  }
  return result
}

const apiBase = () => `${env.VITE_API_URL.replace(/\/$/, '')}/api`

async function authorised(path, options) {
  const { data } = await supabase.auth.getSession()
  try {
    return await fetch(`${apiBase()}${path}`, { ...options, headers: { Authorization: `Bearer ${data.session?.access_token}` } })
  } catch {
    throw new Error('Cannot reach KNOVA. Check your connection and try again.')
  }
}

// Sends a file. The question upload lists every problem it finds, so they are shown in full.
export async function upload(path, file) {
  const form = new FormData()
  form.append('file', file)
  const response = await authorised(path, { method: 'POST', body: form })
  const result = await response.json().catch(() => ({}))
  if (!response.ok) {
    const d = result.detail
    if (typeof d === 'string') throw new Error(d)
    if (d?.errors) throw new Error(d.errors.join('\n') + (d.total > d.errors.length ? `\n…and ${d.total - d.errors.length} more` : ''))
    throw new Error('The upload failed. Check the file and try again.')
  }
  return result
}

export async function download(path, filename) {
  const response = await authorised(path)
  if (!response.ok) throw new Error('Could not download the file.')
  const url = URL.createObjectURL(await response.blob())
  const link = Object.assign(document.createElement('a'), { href: url, download: filename })
  link.click()
  URL.revokeObjectURL(url)
}
