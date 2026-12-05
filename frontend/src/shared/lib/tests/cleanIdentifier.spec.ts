import { describe, it, expect } from 'vitest'
import { cleanIdentifier, cleanValue } from '@/shared/lib/cleanIdentifier'

describe('cleanIdentifier', () => {
  it('strips a dotted namespace prefix from an identifier', () => {
    expect(cleanIdentifier('Context.SearchSpace.threads')).toBe('threads')
  })

  it('leaves a plain identifier unchanged', () => {
    expect(cleanIdentifier('threads')).toBe('threads')
  })

  it('leaves an integer value unchanged', () => {
    expect(cleanIdentifier(16)).toBe('16')
  })

  it('does not truncate a decimal value at the decimal point', () => {
    expect(cleanIdentifier(2.4)).toBe('2.4')
    expect(cleanIdentifier('2.4')).toBe('2.4')
  })

  it('leaves a negative decimal value unchanged', () => {
    expect(cleanIdentifier(-3.14)).toBe('-3.14')
  })
})

describe('cleanValue', () => {
  it('gives a string its own name', () => {
    expect(cleanValue('Context.SearchSpace.frequency.twelve_hundred_hertz')).toBe('twelve_hundred_hertz')
  })

  it('leaves a number a number', () => {
    expect(cleanValue(16)).toBe(16)
    expect(cleanValue(2.4)).toBe(2.4)
  })

  it('leaves a value that is not a string or a number as it is', () => {
    expect(cleanValue(undefined)).toBeUndefined()
    expect(cleanValue(true)).toBe(true)
  })
})
