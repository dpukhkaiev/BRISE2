const POSITIVE_INFINITY_TOKEN = '"__POSITIVE_INFINITY__"'
const NEGATIVE_INFINITY_TOKEN = '"__NEGATIVE_INFINITY__"'
const NAN_TOKEN = '"__NAN__"'

// main-node emits raw Infinity/-Infinity/NaN tokens for unbounded objective boundaries
// (e.g. MinExpectedValue/MaxExpectedValue) and undefined results, which are not valid JSON.
// Swap them then restore the real Infinity/-Infinity/NaN numbers. A token is restored where it is a value, never
// inside a string (a key or a value): a string literal is matched whole and left as it is.
export function parseJsonWithInfinity(raw: string): any {
   const clean = raw.replace(/"(?:[^"\\]|\\.)*"|-?Infinity|NaN/g, (match) => {
      if (match.startsWith('"')) return match
      if (match === '-Infinity') return NEGATIVE_INFINITY_TOKEN
      if (match === 'Infinity') return POSITIVE_INFINITY_TOKEN
      return NAN_TOKEN
   })

   return JSON.parse(clean, (_key, value) => {
      if (value === '__POSITIVE_INFINITY__') return Infinity
      if (value === '__NEGATIVE_INFINITY__') return -Infinity
      if (value === '__NAN__') return NaN
      return value
   })
}
