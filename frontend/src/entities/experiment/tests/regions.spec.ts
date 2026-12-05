import { describe, it, expect } from 'vitest'
import { regionLabel, configurationsOfRegion, configurationsWithParameters } from '@/entities/experiment/lib/regions'
import type { SearchSpaceRegion } from '@/entities/experiment/model/experiment.model'

describe('regionLabel', () => {
    const region = (ActivationCategory: string): SearchSpaceRegion => ({ ActivationCategory, Parameters: [] })

    it('labels the region of top-level parameters', () => {
        expect(regionLabel(region('root'))).toBe('Top-level parameters')
    })

    it.each([
        ['Context.SearchSpace.Algorithm.A', 'Algorithm.A'],
        ['Context.SearchSpace.Algorithm.A.beta.high', 'Algorithm.A.beta.high']
    ])('labels the nested region %s by its activation path', (activationCategory, label) => {
        expect(regionLabel(region(activationCategory))).toBe(label)
    })
})

describe('configurationsWithParameters', () => {
    const regionA = { parameters: { 'Context.SearchSpace.Algorithm.A.alpha': 0.1, 'Context.SearchSpace.Algorithm.A.beta': 2 } }
    const regionB = { parameters: { 'Context.SearchSpace.Algorithm.B.gamma': 3 } }

    it('keeps only configurations in which every given parameter is active', () => {
        expect(configurationsWithParameters(
            [regionA, regionB],
            ['Context.SearchSpace.Algorithm.A.alpha', 'Context.SearchSpace.Algorithm.A.beta']
        )).toEqual([regionA])
    })

    it('drops a configuration in which only some of the given parameters are active', () => {
        const onlyAlpha = { parameters: { 'Context.SearchSpace.Algorithm.A.alpha': 0.2 } }

        expect(configurationsWithParameters(
            [regionA, onlyAlpha],
            ['Context.SearchSpace.Algorithm.A.alpha', 'Context.SearchSpace.Algorithm.A.beta']
        )).toEqual([regionA])
    })

    it('treats a parameter with a falsy value as active', () => {
        const zeroAndEmpty = { parameters: { 'Context.SearchSpace.threads': 0, 'Context.SearchSpace.mode': '' } }

        expect(configurationsWithParameters(
            [zeroAndEmpty, regionB],
            ['Context.SearchSpace.threads', 'Context.SearchSpace.mode']
        )).toEqual([zeroAndEmpty])
    })

    it('keeps all configurations when no parameter is given', () => {
        expect(configurationsWithParameters([regionA, regionB], [])).toEqual([regionA, regionB])
    })

    it('keeps nothing when there are no configurations', () => {
        expect(configurationsWithParameters([], ['Context.SearchSpace.Algorithm.A.alpha'])).toEqual([])
    })
})

describe('configurationsOfRegion', () => {
    const alpha = { Name: 'Context.SearchSpace.Algorithm.A.alpha', Type: 'FloatHyperparameter', Level: 1, Lower: 0, Upper: 1, Inactive: -1 }
    const beta = { Name: 'Context.SearchSpace.Algorithm.A.beta', Type: 'IntegerHyperparameter', Level: 1, Lower: 1, Upper: 10, Inactive: -8 }
    const regionA = { ActivationCategory: 'Context.SearchSpace.Algorithm.A', Parameters: [alpha, beta] }

    const both = { parameters: { 'Context.SearchSpace.Algorithm.A.alpha': 0.1, 'Context.SearchSpace.Algorithm.A.beta': 2 } }
    const onlyAlpha = { parameters: { 'Context.SearchSpace.Algorithm.A.alpha': 0.2 } }
    const otherRegion = { parameters: { 'Context.SearchSpace.Algorithm.B.gamma': 3 } }

    it('keeps the configurations in which a parameter of the region is active, whichever it is', () => {
        expect(configurationsOfRegion([both, onlyAlpha, otherRegion], regionA)).toEqual([both, onlyAlpha])
    })

    it('drops the configurations of other regions', () => {
        expect(configurationsOfRegion([otherRegion], regionA)).toEqual([])
    })

    it('keeps every configuration for a region without parameters that a configuration must have', () => {
        const root = { ActivationCategory: 'root', Parameters: [{ ...alpha, Name: 'Context.SearchSpace.Algorithm' }] }
        const configuration = { parameters: { 'Context.SearchSpace.Algorithm': 'Context.SearchSpace.Algorithm.A' } }

        expect(configurationsOfRegion([configuration, configuration], root)).toEqual([configuration, configuration])
    })
})
