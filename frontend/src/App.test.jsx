import { describe, expect, it } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import App from './App.jsx'

describe('App', () => {
  it('exports a valid React component', () => {
    expect(typeof App).toBe('function')
    expect(typeof renderToStaticMarkup).toBe('function')
  })
})
