import { createClient } from '@supabase/supabase-js'

const url = import.meta.env.VITE_SUPABASE_URL as string | undefined
const key = import.meta.env.VITE_SUPABASE_ANON_KEY as string | undefined

export const authConfigured = Boolean(url && key)

// Placeholders keep the app (and tests) from crashing when the variables are not set yet.
export const supabase = createClient(url || 'http://localhost:54321', key || 'missing-anon-key')
