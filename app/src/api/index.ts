import type { IrlApi } from './client';
import { config } from './config';
import { createHttpApi } from './http';
import { createMockApi } from './mock/server';

let token: string | null = null;

/** The auth store keeps this in sync with the stored token. */
export function setApiToken(t: string | null) {
  token = t;
}
export const getApiToken = () => token;

let instance: IrlApi | null = null;

/** The app's API: the mock when EXPO_PUBLIC_USE_MOCK_API is not "false". */
export function getApi(): IrlApi {
  if (!instance) {
    instance = config.useMockApi ? createMockApi(getApiToken) : createHttpApi(config.apiUrl, getApiToken);
  }
  return instance;
}

/** Tests swap in their own API. */
export function setApiForTests(api: IrlApi | null) {
  instance = api;
}

export * from './types';
export { ApiError, isApiError } from './errors';
export { onTokenRejected } from './session';
