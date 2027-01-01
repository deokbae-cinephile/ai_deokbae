import { useCallback, useEffect, useState } from 'react'
import { ApiError } from './api.ts'

export const told = (e: unknown) => (e instanceof ApiError ? e.message : '잘 안 됐어. 다시 해 줘.')

/** 화면을 열 때 읽고, 고친 뒤 다시 읽는다 */
export function useLoad<T>(load: () => Promise<T>) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState('')
  const again = useCallback(async () => {
    try {
      setData(await load())
      setError('')
    } catch (e) {
      setError(told(e))
    }
  }, [load])
  useEffect(() => void again(), [again])
  /** 고치고 다시 읽는다. 됐으면 true */
  const run = async (work: () => Promise<unknown>) => {
    try {
      await work()
      await again()
      return true
    } catch (e) {
      setError(told(e))
      return false
    }
  }
  return { data, error, run, setData }
}
