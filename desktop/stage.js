const fs = require('fs');
const path = require('path');
const os = require('os');

const source = path.resolve(__dirname, '..');
const destination = path.join(__dirname, 'bundle');
const staging = path.join(os.tmpdir(), `neuroiq-stage-${process.pid}`);

if (fs.existsSync(destination)) fs.rmSync(destination, { recursive: true, force: true });
if (fs.existsSync(staging)) fs.rmSync(staging, { recursive: true, force: true });

const excludedSegments = new Set(['.git', 'node_modules', '.next', '__pycache__', 'dist', 'bundle']);
function shouldCopy(sourcePath) {
  const relative = path.relative(source, sourcePath);
  const parts = relative.split(path.sep);
  if (parts.some(part => excludedSegments.has(part))) return false;
  if (parts.some(part => part.endsWith('.pyc'))) return false;
  if (parts[parts.length - 1] === '.env') return false;
  if (parts[parts.length - 1].startsWith('.env.') && parts[parts.length - 1] !== '.env.example') return false;
  if (relative === path.join('backend', '.env')) return false;
  return true;
}

fs.cpSync(source, staging, { recursive: true, filter: shouldCopy });
fs.renameSync(staging, destination);
console.log(`Staged NeuroIQ project from ${source} to ${destination}`);
