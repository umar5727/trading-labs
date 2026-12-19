/// <reference types="vite/client" />
import type { AppState, Signal } from './types'
import { MOCK_STATE } from './mock'

const BASE = '/api'
const USE_MOCK = import.meta.env.DEV  // flip to false when backend is running

async function get<T>(path: string, fallback: T): Promise<T> {
  if (USE_MOCK) return fallback
  try {
    const r = await fetch(BASE + path)
    if (!r.ok) throw new Error(`HTTP ${r.status}`)
    return await r.json()
  } catch {
    return fallback
  }
}

export async function fetchState(): Promise<AppState> {
  return get('/state', MOCK_STATE)
}

export async function fetchSignals(): Promise<Signal[]> {
  return get('/signals', MOCK_STATE.signals)
}

export async function runScan(): Promise<{ ok: boolean; message?: string }> {
  if (USE_MOCK) return { ok: true, message: 'Scan complete (mock)' }
  const r = await fetch(`${BASE}/scan`, { method: 'POST' })
  return r.json()
}

export async function runScreener(): Promise<{ ok: boolean; message?: string }> {
  if (USE_MOCK) return { ok: true, message: 'Screener complete (mock)' }
  const r = await fetch(`${BASE}/screen`, { method: 'POST' })
  return r.json()
}
