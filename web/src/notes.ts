import { z } from 'zod'
import * as api from './api.ts'

const KEY = 'deokbae-notes'
const Note = z.object({
  id: z.string(),
  kind: z.enum(['memo', 'todo']),
  text: z.string(),
  url: z.string(),
  images: z.array(z.string()),
})

const waiting = (): api.Note[] => {
  try {
    const kept: unknown = JSON.parse(localStorage.getItem(KEY) ?? '[]')
    const notes = z.array(Note).safeParse(kept)
    return notes.success ? notes.data : []
  } catch {
    return []
  }
}

/** 메모를 맥에 보낸다. 연결이 끊겼으면 휴대폰에 두었다가 이어지면 보낸다. 보냈으면 true */
export async function keep(note: Omit<api.Note, 'id'>): Promise<boolean> {
  localStorage.setItem(KEY, JSON.stringify([...waiting(), { ...note, id: crypto.randomUUID() }]))
  return (await flush()) === 0
}

/** 밀린 메모를 차례로 보내고 남은 수를 돌려준다. 같은 메모는 서버가 한 번만 저장한다 */
export async function flush(): Promise<number> {
  for (const note of waiting()) {
    try {
      await api.share(note)
    } catch (e) {
      if (e instanceof api.OfflineError) break
      // 저장할 수 없는 것은 계속 막고 있지 않게 버리고 알린다
      localStorage.setItem(KEY, JSON.stringify(waiting().filter((n) => n.id !== note.id)))
      throw e
    }
    localStorage.setItem(KEY, JSON.stringify(waiting().filter((n) => n.id !== note.id)))
  }
  return waiting().length
}
