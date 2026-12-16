import assert from 'node:assert/strict';
import { createServer } from 'node:http';

const server = createServer((_request, response) => {
  response.writeHead(200, { 'Content-Type': 'application/json' });
  response.end(JSON.stringify({ check: 'node-runtime', status: 'ok' }));
});

await new Promise((resolve, reject) => {
  server.once('error', reject);
  server.listen(0, '127.0.0.1', resolve);
});

try {
  const address = server.address();
  const response = await fetch(`http://127.0.0.1:${address.port}`, {
    signal: AbortSignal.timeout(5000),
  });
  assert.equal(response.status, 200);
  assert.deepEqual(await response.json(), { check: 'node-runtime', status: 'ok' });
  console.log(JSON.stringify({
    node: process.version,
    httpStatus: response.status,
    result: 'PASS',
  }));
} finally {
  server.closeAllConnections();
  await new Promise(resolve => server.close(resolve));
}
