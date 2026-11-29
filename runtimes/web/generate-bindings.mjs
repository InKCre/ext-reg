import { execFileSync, spawnSync } from 'node:child_process'
import { mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

const check = process.argv.includes('--check')
const bindings = 'src/generated'
const output = check ? mkdtempSync(join(tmpdir(), 'inkcre-web-bindings-')) : bindings

try {
  execFileSync('openapi-ts', ['-f', 'openapi-ts.config.ts', '--output', output, '--no-log-file'], {
    stdio: 'inherit',
  })
  execFileSync('prettier', ['--config', '../../.prettierrc.json', '--write', output], {
    stdio: 'inherit',
  })
  if (check) {
    const diff = spawnSync('git', ['diff', '--no-index', '--name-only', '--', bindings, output], {
      stdio: 'inherit',
    })
    if (diff.error) throw diff.error
    if (diff.status !== 0) {
      console.error(
        'Web Runtime bindings differ. Run pnpm contracts:generate at the workspace root.',
      )
      process.exitCode = diff.status ?? 1
    }
  }
} finally {
  if (check) rmSync(output, { recursive: true, force: true })
}
