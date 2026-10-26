import {configDefaults,defineConfig} from 'vitest/config'
import current from './vitest.config'

// Run from the external restored frontend: unchanged assertions + historical asset,
// using the current source adapter through the current configuration's @ alias.
export default defineConfig({...current,test:{...current.test,include:['integration/export-fixture.test.ts'],exclude:configDefaults.exclude}})
