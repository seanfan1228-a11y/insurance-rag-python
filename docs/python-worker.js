const indexURL = 'https://cdn.jsdelivr.net/pyodide/v314.0.8/full/';
let runtime;

async function initialize() {
  const [module, source] = await Promise.all([
    import(indexURL + 'pyodide.mjs'),
    fetch(new URL('./policy_engine.py?v=5', import.meta.url)),
  ]);
  if (!source.ok) throw new Error('Python source could not be loaded.');
  const pyodide = await module.loadPyodide({ indexURL });
  pyodide.FS.writeFile('/home/pyodide/policy_engine.py', await source.text());
  pyodide.runPython('from policy_engine import browser_dispatch');
  return pyodide.globals.get('browser_dispatch');
}

self.addEventListener('message', async ({ data: { id, payload } }) => {
  try {
    runtime ??= initialize();
    const dispatch = await runtime;
    self.postMessage({ id, result: JSON.parse(dispatch(JSON.stringify(payload))) });
  } catch (error) {
    self.postMessage({ id, error: error.message });
  }
});

