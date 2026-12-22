import { BackendCoordinator } from './backend-coordinator';

export { BackendCoordinator };

export interface Env {
  ASSETS: Fetcher;
  BACKEND_COORDINATOR: DurableObjectNamespace;
  SHARED_SECRET: string;
  OCI_REGION?: string;
  OCI_TENANCY_ID?: string;
  OCI_USER_ID?: string;
  OCI_KEY_FINGERPRINT?: string;
  OCI_PRIVATE_KEY?: string;
  OCI_INSTANCE_ID?: string;
}

const EMPTY_BODY_SHA256 = '47DEQpj8HBSa+/TImW+5JCeuQeRkm5NMpJWZG3hSuFU=';

function getCoordinatorStub(env: Env): DurableObjectStub {
  const id = env.BACKEND_COORDINATOR.idFromName('singleton');
  return env.BACKEND_COORDINATOR.get(id);
}

async function sendOracleInstanceRequest(env: Env, method: string, query: string): Promise<Response> {
  const host = `iaas.${env.OCI_REGION}.oraclecloud.com`;
  const path = `/20160918/instances/${env.OCI_INSTANCE_ID}${query}`;
  const date = new Date().toUTCString();
  const headers = new Headers();
  headers.set('date', date);

  let signedHeaderNames = '(request-target) date host';
  let signingString = `(request-target): ${method.toLowerCase()} ${path}\ndate: ${date}\nhost: ${host}`;
  if (method === 'POST') {
    headers.set('content-type', 'application/json');
    headers.set('content-length', '0');
    headers.set('x-content-sha256', EMPTY_BODY_SHA256);
    signedHeaderNames = `${signedHeaderNames} content-length content-type x-content-sha256`;
    signingString = `${signingString}\ncontent-length: 0\ncontent-type: application/json\nx-content-sha256: ${EMPTY_BODY_SHA256}`;
  }

  const pemBody = env.OCI_PRIVATE_KEY!.replace(/-----[A-Z ]+-----/g, '').replace(/\s+/g, '');
  const pemBinary = atob(pemBody);
  const keyBytes = new Uint8Array(pemBinary.length);
  for (let index = 0; index < pemBinary.length; index++) {
    keyBytes[index] = pemBinary.charCodeAt(index);
  }
  const key = await crypto.subtle.importKey(
    'pkcs8',
    keyBytes,
    { name: 'RSASSA-PKCS1-v1_5', hash: 'SHA-256' },
    false,
    ['sign'],
  );
  const signatureBytes = new Uint8Array(
    await crypto.subtle.sign('RSASSA-PKCS1-v1_5', key, new TextEncoder().encode(signingString)),
  );
  let signatureBinary = '';
  for (const byte of signatureBytes) {
    signatureBinary += String.fromCharCode(byte);
  }

  const keyId = `${env.OCI_TENANCY_ID}/${env.OCI_USER_ID}/${env.OCI_KEY_FINGERPRINT}`;
  headers.set(
    'authorization',
    `Signature version="1",keyId="${keyId}",algorithm="rsa-sha256",headers="${signedHeaderNames}",signature="${btoa(signatureBinary)}"`,
  );

  let body: string | undefined = undefined;
  if (method === 'POST') {
    body = '';
  }
  return fetch(`https://${host}${path}`, { method: method, headers: headers, body: body });
}

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    const url = new URL(request.url);
    let response: Response;

    if (url.pathname === '/api/backend-status') {
      const coordinator = getCoordinatorStub(env);
      const statusResponse = await coordinator.fetch('https://coordinator/status');
      response = new Response(statusResponse.body, statusResponse);
      response.headers.set('Cache-Control', 'no-store');
    } else if (url.pathname === '/api/server-start' && request.method === 'POST') {
      if (!env.OCI_INSTANCE_ID || !env.OCI_PRIVATE_KEY) {
        response = Response.json(
          { error: 'server control not configured', message: 'Este ambiente não liga o servidor pela interface.' },
          { status: 501 },
        );
      } else {
        const instanceResponse = await sendOracleInstanceRequest(env, 'GET', '');
        if (!instanceResponse.ok) {
          response = Response.json(
            { error: 'oracle error', message: `A Oracle respondeu ${instanceResponse.status} ao consultar o servidor.` },
            { status: 502 },
          );
        } else {
          const instance = await instanceResponse.json<{ lifecycleState: string }>();
          if (instance.lifecycleState === 'STOPPED') {
            const startResponse = await sendOracleInstanceRequest(env, 'POST', '?action=START');
            if (!startResponse.ok) {
              response = Response.json(
                { error: 'oracle error', message: `A Oracle respondeu ${startResponse.status} ao ligar o servidor.` },
                { status: 502 },
              );
            } else {
              response = Response.json({ server_state: 'STARTING' });
            }
          } else {
            response = Response.json({ server_state: instance.lifecycleState });
          }
        }
      }
      response.headers.set('Cache-Control', 'no-store');
    } else if (url.pathname.startsWith('/internal/backend/')) {
      if (request.headers.get('Authorization') !== `Bearer ${env.SHARED_SECRET}`) {
        response = new Response('unauthorized', { status: 401 });
      } else {
        const coordinator = getCoordinatorStub(env);
        const action = url.pathname.replace('/internal/backend/', '');
        response = await coordinator.fetch(`https://coordinator/${action}`, {
          method: request.method,
          headers: request.headers,
          body: request.body,
        });
      }
    } else if (url.pathname.startsWith('/api/')) {
      const coordinator = getCoordinatorStub(env);
      const statusResponse = await coordinator.fetch('https://coordinator/status');
      const status = await statusResponse.json<{ state: string; public_url: string | null }>();
      if (!status.public_url) {
        const message =
          status.state === 'starting'
            ? 'backend registrado, tunel ainda nao esta pronto'
            : 'nenhum backend conectado';
        response = Response.json({ state: status.state, error: message }, { status: 503 });
        response.headers.set('Cache-Control', 'no-store');
      } else {
        const proxyUrl = status.public_url + url.pathname + url.search;
        const proxyHeaders = new Headers(request.headers);
        proxyHeaders.set('Authorization', `Bearer ${env.SHARED_SECRET}`);
        try {
          response = await fetch(proxyUrl, {
            method: request.method,
            headers: proxyHeaders,
            body: request.method === 'GET' || request.method === 'HEAD' ? undefined : request.body,
          });
        } catch {
          response = Response.json(
            {
              error: 'backend unreachable',
              message: 'O tunel do backend nao respondeu. Verifique se ele continua rodando na maquina.',
            },
            { status: 502 },
          );
        }
      }
    } else {
      response = await env.ASSETS.fetch(request);
    }

    return response;
  },
};
