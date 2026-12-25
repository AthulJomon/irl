import { DEFAULT_API_URL, devServerIp, normalizeApiUrl, resolveApiSettings } from '../src/api/apiSettings';

describe('which API the app talks to', () => {
  it('uses the stand-in API when nothing is set', () => {
    expect(resolveApiSettings({})).toEqual({
      mode: 'mock',
      useMockApi: true,
      apiUrl: DEFAULT_API_URL,
      warning: null,
    });
  });

  it('stays on the stand-in for any value but "false"', () => {
    for (const useMock of ['true', 'TRUE', '', 'yes', '0']) {
      expect(resolveApiSettings({ useMock, apiUrl: 'https://api.irl.app' }).mode).toBe('mock');
    }
  });

  it('switches to the real backend with USE_MOCK_API=false, in any case', () => {
    for (const useMock of ['false', 'False', ' FALSE ']) {
      const s = resolveApiSettings({ useMock, apiUrl: 'https://api.irl.app' });
      expect(s).toEqual({ mode: 'real', useMockApi: false, apiUrl: 'https://api.irl.app', warning: null });
    }
  });

  it('defaults the real backend to localhost:8000 when no address is given', () => {
    expect(resolveApiSettings({ useMock: 'false' }).apiUrl).toBe('http://localhost:8000');
    expect(resolveApiSettings({ useMock: 'false', apiUrl: '   ' }).apiUrl).toBe('http://localhost:8000');
  });

  it('drops trailing slashes and /v1, since the client adds /v1 itself', () => {
    expect(normalizeApiUrl(' https://api.irl.app/ ')).toBe('https://api.irl.app');
    expect(normalizeApiUrl('https://api.irl.app/v1')).toBe('https://api.irl.app');
    expect(normalizeApiUrl('https://api.irl.app/v1/')).toBe('https://api.irl.app');
    expect(normalizeApiUrl('https://example.com/irl/v1')).toBe('https://example.com/irl');
  });

  it('points localhost at the dev server computer so a phone on Wi-Fi reaches it', () => {
    const s = resolveApiSettings({ useMock: 'false', apiUrl: 'http://localhost:8000' }, '192.168.1.10:8081');
    expect(s.apiUrl).toBe('http://192.168.1.10:8000');
    expect(resolveApiSettings({ useMock: 'false', apiUrl: 'http://127.0.0.1:8000/' }, '10.0.0.5:8081').apiUrl).toBe(
      'http://10.0.0.5:8000',
    );
  });

  it('leaves other addresses alone, and ignores tunnel or loopback dev hosts', () => {
    expect(resolveApiSettings({ useMock: 'false', apiUrl: 'http://10.0.2.2:8765' }, '192.168.1.10:8081').apiUrl).toBe(
      'http://10.0.2.2:8765',
    );
    expect(
      resolveApiSettings({ useMock: 'false', apiUrl: 'http://localhost:8000' }, 'abc-anon-8081.exp.direct').apiUrl,
    ).toBe('http://localhost:8000');
    expect(devServerIp('127.0.0.1:8081')).toBeNull();
    expect(devServerIp(undefined)).toBeNull();
    expect(devServerIp('192.168.1.10:8081')).toBe('192.168.1.10');
  });

  it('falls back to the stand-in, with a reason, when the address is not http(s)', () => {
    for (const apiUrl of ['api.irl.app', 'ftp://api.irl.app', 'http://bad host']) {
      const s = resolveApiSettings({ useMock: 'false', apiUrl });
      expect(s.mode).toBe('mock');
      expect(s.useMockApi).toBe(true);
      expect(s.warning).toMatch(/isn't an http/);
    }
  });
});
