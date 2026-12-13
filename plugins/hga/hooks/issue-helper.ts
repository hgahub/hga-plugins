import type { EngineInterface } from 'claude-code'

// Windows' App Execution Alias for a Python that is not installed: it runs, prints a message in the system's language
// and exits with 49 (started with arguments) or 9009 (from a console). The English text is only one of its spellings,
// so the exit code decides; hga_issue.py itself exits with 0, 1 or 2.
const STORE_STUB = 'Python was not found'
const STORE_STUB_EXIT = [49, 9009]
const isStoreStub = (res: { exitCode: number; stdout: string; stderr: string }) =>
  res.exitCode !== 0 && (STORE_STUB_EXIT.includes(res.exitCode) || `${res.stderr}${res.stdout}`.includes(STORE_STUB))

// Runs the helper script with the first Python that works: python3 (macOS/Linux), python, then Windows' py launcher,
// which finds an installed Python even when the Store aliases come first on PATH.
export async function helper($: EngineInterface, args: string[], timeoutMs: number) {
  const script = `${$.plugin.root}/skills/issue/scripts/hga_issue.py`
  let last: unknown = null
  for (const py of [['python3'], ['python'], ['py', '-3']]) {
    try {
      const res = await $.process.run([...py, script, ...args], { timeoutMs })
      if (isStoreStub(res)) {
        last = new Error(`${py[0]}: Microsoft Store alias, no Python installed (exit code ${res.exitCode})`)
        continue
      }
      return res
    } catch (err) {
      // A missing command says less than a Store alias that was found: the alias's error stays.
      last ??= err
    }
  }
  throw last instanceof Error ? last : new Error('no Python found (python3 / python / py -3)')
}
