import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach } from 'vitest'

afterEach(cleanup)
// jsdom에는 그리기와 스크롤이 없다
HTMLCanvasElement.prototype.getContext = () => null
// 요즘 브라우저의 scrollIntoView는 Promise를 돌려준다
Element.prototype.scrollIntoView = (() => Promise.resolve()) as () => void
