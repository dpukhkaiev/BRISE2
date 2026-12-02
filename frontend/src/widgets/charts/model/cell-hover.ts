import type { PointExp } from '../../../entities/main/model/plot.store'
import { cleanIdentifier } from '../../../shared/lib'

// the number of configurations of a cell listed in its hover
const MAX_LISTED_CONFIGURATIONS = 10

// a result in four significant digits
export function formatResult(result: unknown): string {
    return typeof result === 'number' ? String(Number(result.toPrecision(4))) : String(result)
}

// the hover of a cell: the number of its configurations, then each with its active parameters and its result of the
// objective, at most MAX_LISTED_CONFIGURATIONS of them
export function hoverOfCell(cell: PointExp[], objective: string): string {
    if (cell.length === 0) return ''
    const lines = [`${cell.length} configuration${cell.length === 1 ? '' : 's'}`]
    for (const configuration of cell.slice(0, MAX_LISTED_CONFIGURATIONS)) {
        const listed = Object.entries(configuration.parameters)
            .map(([name, value]) => `${cleanIdentifier(name)}=${cleanIdentifier(value)}`)
            .join(', ')
        lines.push(`${listed}: ${formatResult(configuration.results[objective])}`)
    }
    if (cell.length > MAX_LISTED_CONFIGURATIONS) {
        lines.push(`and ${cell.length - MAX_LISTED_CONFIGURATIONS} more`)
    }
    return lines.join('<br>')
}
