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
