const fs = require('fs');
const path = require('path');

const source = path.resolve(__dirname, '..');
const destination = path.join(__dirname, 'bundle');
// Keep staging outside the source tree but on the same volume as the
// destination. This avoids cross-drive rename errors and recursive-copy-into-self.
const staging = path.join(path.dirname(source), `.neuroiq-stage-${process.pid}`);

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
  return true;
}

try {
  fs.cpSync(source, staging, { recursive: true, filter: shouldCopy });
  fs.renameSync(staging, destination);
  console.log(`Staged NeuroIQ project from ${source} to ${destination}`);
} catch (error) {
  fs.rmSync(staging, { recursive: true, force: true });
  throw error;
}
