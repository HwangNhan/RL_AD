import {expect,it} from 'vitest'
import {evaluateDatasetIntegrity} from '@/utils/dataset-status'

const facts = {validationStatus:'registered',nodeCount:340,integrityPassed:undefined}

it('gives the same status to two datasets with the same facts, whatever their ids',() => {
  const ids = ['UP_aaaaaaaaaaaaaaaa','UP_9ae74dfe117f4ef2','UP_43e41dd21ecb4860','anything']
  const results = ids.map(id => evaluateDatasetIntegrity({id,...facts}))
  expect(new Set(results.map(r => JSON.stringify(r))).size).toBe(1)
})

it('is verified only by what the backend says, never by an id',() => {
  expect(evaluateDatasetIntegrity({id:'UP_9ae74dfe117f4ef2',...facts}).isVerified).toBe(false)
  expect(evaluateDatasetIntegrity({id:'UP_1',validationStatus:'verified',nodeCount:3}).isVerified).toBe(true)
  expect(evaluateDatasetIntegrity({id:'UP_2',validationStatus:'validated',integrityPassed:true,nodeCount:3}).isVerified).toBe(true)
  expect(evaluateDatasetIntegrity({id:'UP_3',validationStatus:'failed',nodeCount:3}).canAnalyze).toBe(false)
})
