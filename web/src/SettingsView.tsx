import { useId, useState, type ReactNode } from 'react'
import * as api from './api.ts'
import { Part, Select, field } from './ui.tsx'
import { useLoad } from './useLoad.ts'

function Switch({
  label,
  note,
  on,
  onChange,
}: {
  label: string
  note?: string
  on: boolean
  onChange: (on: boolean) => void
}) {
  return (
    <label className="flex min-h-11 items-center justify-between gap-4 py-1">
      <span>
        {label}
        {note && <span className="block text-sm text-soft">{note}</span>}
      </span>
      <input
        type="checkbox"
        role="switch"
        checked={on}
        onChange={(e) => onChange(e.target.checked)}
        className="size-7 shrink-0 accent-ink"
      />
    </label>
  )
}

function Field({ label, children }: { label: string; children: (id: string) => ReactNode }) {
  const id = useId()
  return (
    <p className="py-1">
      <label htmlFor={id}>{label}</label>
      {children(id)}
    </p>
  )
}

const load = async () => ({ settings: await api.settings(), models: await api.models() })

export function SettingsView({ onChange }: { onChange: (s: api.Settings) => void }) {
  const { data, error, run, setData } = useLoad(load)
  const [place, setPlace] = useState<string | null>(null)
  const [saved, setSaved] = useState('')
  if (!data) return <p role="status">{error || '불러오는 중'}</p>
  const { settings: s, models } = data

  async function put(values: Partial<api.Settings>) {
    setSaved('')
    await run(async () => {
      const next = await api.save(values)
      setData((d) => d && { ...d, settings: next })
      onChange(next)
      setPlace(null)
      setSaved('저장했어')
    })
  }

  return (
    <>
      <p role="status" className="min-h-6">
        {!error && saved}
      </p>
      {error && <p role="alert">{error}</p>}
      <Part title="말하기와 듣기">
        <Switch label="소리로 답하기" on={!s.mute} onChange={(on) => void put({ mute: !on })} />
        <Switch
          label={'"덕배형"이라고 부르면 듣기'}
          note="이 화면을 열어 둔 동안만. 부르지 않은 말은 저장하지 않아."
          on={s.wake}
          onChange={(wake) => void put({ wake })}
        />
      </Part>
      <Part title="측면 버튼">
        <p>
          휴대폰 설정에서 &quot;디지털 어시스턴트 앱&quot;을 찾아 AI Deokbae로 바꾸면, 측면 버튼을 길게 눌러 바로 말할
          수 있어.
        </p>
        <Switch
          label="잠금 화면에서도 듣기"
          note="켜 두면 휴대폰을 주운 사람도 일정을 물을 수 있어. 끄면 잠금을 푼 뒤에 들어."
          on={s.locked}
          onChange={(locked) => void put({ locked })}
        />
      </Part>
      <Part title="알림">
        <Switch
          label="나가기 전에 알리기"
          note="장소를 적은 일정만. 걸리는 시간은 거리로 어림해."
          on={s.leave}
          onChange={(leave) => void put({ leave })}
        />
        <Field label="아침 브리핑">
          {(id) => (
            <input
              id={id}
              type="time"
              value={s.briefing}
              onChange={(e) => void put({ briefing: e.target.value })}
              className={field}
            />
          )}
        </Field>
        <Field label="저녁 정리">
          {(id) => (
            <input
              id={id}
              type="time"
              value={s.evening}
              onChange={(e) => void put({ evening: e.target.value })}
              className={field}
            />
          )}
        </Field>
        <p className="text-sm text-soft">시각을 비우면 보내지 않아.</p>
        <Switch
          label="알림에 내용 숨기기"
          note="잠금 화면에 제목만 보여."
          on={s.private_push}
          onChange={(private_push) => void put({ private_push })}
        />
      </Part>
      <Part title="장소">
        <Field label="기본 지역">
          {(id) => (
            <input
              id={id}
              value={place ?? s.place}
              onChange={(e) => setPlace(e.target.value)}
              onBlur={() => place !== null && place !== s.place && void put({ place })}
              className={field}
            />
          )}
        </Field>
        <p className="text-sm text-soft">위치를 모를 때 이곳의 날씨를 봐.</p>
        <Field label="길 안내 앱">
          {(id) => (
            <Select
              id={id}
              value={s.navi}
              options={['네이버 지도', '티맵', '카카오맵'].map((n) => [n, n])}
              onChange={(navi) => void put({ navi })}
            />
          )}
        </Field>
      </Part>
      <Part title="모델">
        <Field label="답하는 모델">
          {(id) => (
            <Select
              id={id}
              value={s.model || models.now}
              options={[...new Set([models.now, ...models.models])].map((m) => [m, m])}
              onChange={(model) => void put({ model })}
            />
          )}
        </Field>
        <p className="text-sm text-soft">모두 이 맥 안에서 돌아. 바꾸면 첫 답이 늦을 수 있어.</p>
      </Part>
    </>
  )
}
